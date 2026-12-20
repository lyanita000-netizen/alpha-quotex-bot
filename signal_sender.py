"""
بوت إشارات تلقائي لقناة تيليجرام (يعمل كل 5 دقائق عبر GitHub Actions).
 
الاستراتيجية (اجتازت الاختبار التاريخي backtest.py):
    RSI(14) أقل من 25 + السعر تحت نطاق بولنجر بـ 2.5 انحراف  → call
    RSI(14) أعلى من 75 + السعر فوق نطاق بولنجر بـ 2.5 انحراف → put
 
النسبة المعروضة (Forecast) ليست رقماً مخترعاً: هي نسبة نجاح نفس الإشارة تاريخياً
مجمّعة على كل الأزواج (آخر ~58 يوماً)، وتُنشر الإشارة فقط إذا كانت النسبة أعلى من
نسبة التعادل (MIN_FORECAST).
 
كل تشغيل:
  1) يفحص الصفقات المعلّقة وينشر النتيجة (WIN ✅ / Loss 💔 / Draw ➖) كرد على الإشارة،
     وإن كان MAX_STEPS أكبر من 1 ينشر إشارة تعويض بعد الخسارة (الخسارة لا تُخفى).
  2) يختار أقوى الإشارات ويوزعها على عملات مختلفة.
 
كل الإعدادات تأتي من متغيرات البيئة (Secrets) وليس من الكود.
"""
import json
import logging
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
 
import pandas as pd
import requests
 
# ================= الإعدادات =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL_ID = os.environ.get("CHANNEL_ID", "")
AFFILIATE_LINK = os.environ.get(
    "AFFILIATE_LINK", "https://broker-qx.pro/sign-up/?lid=2446934"
)
RESULT_AS_REPLY = os.environ.get("RESULT_AS_REPLY", "1").strip() == "1"   # 0 = النتيجة رسالة مستقلة بدل رد
SEQUENTIAL = os.environ.get("SEQUENTIAL", "0").strip() == "1"            # 1 = صفقة واحدة في كل مرة، وننتظر نتيجتها
MAX_PENDING = max(1, int(os.environ.get("MAX_PENDING", "1")))            # أقصى عدد صفقات مفتوحة معاً في وضع التسلسل (1 = صفقة واحدة)
TZ_LABEL = os.environ.get("TZ_LABEL", "Quotex time").strip()             # اسم التوقيت الظاهر في الرسالة (مثلاً UTC)
SHOW_LINK_IN_TEXT = os.environ.get("SHOW_LINK_IN_TEXT", "0").strip() == "1"   # 1 = رابط التسجيل مكتوباً في نص الإشارة
COMPENSATION_SILENT = os.environ.get("COMPENSATION_SILENT", "0").strip() == "1"  # 1 = لا ننشر رسائل التعويض، فقط النتيجة النهائية
DEMO_LINK = os.environ.get("DEMO_LINK", "").strip()              # رابط الحساب التجريبي المجاني (اختياري)
DOWNLOAD_LINK = os.environ.get("DOWNLOAD_LINK", "").strip()      # رابط تحميل تطبيق المنصة (اختياري)
LESSONS_LINK = os.environ.get("LESSONS_LINK", "").strip()        # رابط قناة الدروس (اختياري)
 
 
def _build_markup() -> dict:
    rows = []
    first = [{"text": "🔗 سجّل الآن | REGISTER", "url": AFFILIATE_LINK}]
    if DEMO_LINK:
        first.append({"text": "🎮 حساب تجريبي مجاني", "url": DEMO_LINK})
    rows.append(first)
    second = []
    if DOWNLOAD_LINK:
        second.append({"text": "📲 حمّل التطبيق", "url": DOWNLOAD_LINK})
    if LESSONS_LINK:
        second.append({"text": "🎓 قناة الدروس", "url": LESSONS_LINK})
    if second:
        rows.append(second)
    return {"inline_keyboard": rows}
 
 
REGISTER_MARKUP = _build_markup()
DEFAULT_PAIRS = (
    "EURUSD,GBPUSD,AUDUSD,NZDUSD,USDJPY,USDCAD,USDCHF,"
    "EURJPY,GBPJPY,AUDJPY,NZDJPY,CADJPY,CHFJPY,"
    "EURGBP,EURAUD,EURNZD,EURCAD,EURCHF,"
    "GBPAUD,GBPCAD,GBPCHF,GBPNZD,"
    "AUDCAD,AUDCHF,AUDNZD,NZDCAD,CADCHF"
)
PAIRS = [
    p.strip().upper()
    for p in os.environ.get("PAIRS", DEFAULT_PAIRS).split(",")
    if p.strip()
]
MIN_FORECAST = float(os.environ.get("MIN_FORECAST", "56"))          # ≈ نسبة التعادل عند عائد 85%
MIN_SAMPLES = int(os.environ.get("MIN_SAMPLES", "300"))             # أقل عدد صفقات تاريخية نثق به
MAX_SIGNALS_PER_DAY = int(os.environ.get("MAX_SIGNALS_PER_DAY", "120"))
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_PER_RUN", "6"))
MAX_PER_PAIR_PER_DAY = int(os.environ.get("MAX_PER_PAIR_PER_DAY", "6"))
MAX_STEPS = int(os.environ.get("MAX_STEPS", "2"))                   # 2 = الصفقة + تعويض واحد (1 = بلا تعويض)
FORECAST_EVERY_H = int(os.environ.get("FORECAST_EVERY_H", "3"))      # منشور توقعات كل N ساعات (UTC)
FORECAST_CHECK_H = int(os.environ.get("FORECAST_CHECK_H", "3"))      # بعد كم ساعة نقيّم صحة التوقع
SESSION_PAIRS = {
    "Asia 🌏": "USDJPY,AUDJPY,NZDJPY,AUDUSD,NZDUSD,EURJPY,GBPJPY,AUDNZD,CADJPY,CHFJPY",
    "Europe 🌍": "EURUSD,GBPUSD,EURGBP,EURCHF,EURJPY,GBPJPY,USDCHF,EURAUD,GBPCHF,EURCAD",
    "New York 🌎": "EURUSD,GBPUSD,USDCAD,USDJPY,AUDUSD,USDCHF,EURCAD,GBPCAD,AUDCAD,NZDUSD",
    "Late session 🌙": "USDJPY,AUDUSD,NZDUSD,EURUSD,GBPUSD,USDCAD,AUDJPY,NZDJPY",
}
LIVE_MIN = float(os.environ.get("LIVE_MIN", "52"))                   # أقل نسبة حية مقبولة لقاعدة (بعد 40 صفقة على الأقل)
LIVE_WINDOW = int(os.environ.get("LIVE_WINDOW", "60"))               # عدد آخر صفقات أولى تُحسب لكل قاعدة
READY_BUFFER_SEC = int(os.environ.get("READY_BUFFER_SEC", "3"))        # انتظار بعد إغلاق شمعة النتيجة (الجدولة تبدأ بعد ~25 ثانية)
SUMMARY_HOUR_UTC = int(os.environ.get("SUMMARY_HOUR_UTC", "21"))    # 21:00 UTC = 22:00 الجزائر
COOLDOWN_MIN = int(os.environ.get("COOLDOWN_MIN", "15"))
MAX_DELAY_MIN = int(os.environ.get("MAX_DELAY_MIN", "3"))
TZ_OFFSET = int(os.environ.get("TZ_OFFSET", "-7"))                  # توقيت منصة Quotex (UTC-7)
STATE_FILE = Path(os.environ.get("STATE_FILE", "state.json"))
 
CANDLE_MIN = 5            # فريم M5، والصفقة مدتها شمعة واحدة (5 دقائق)
RSI_PERIOD = 14
BB_PERIOD = 20
# القواعد المعتمدة (نجحت في الباكتست بشروط 99%) بصيغة  RSI_منخفض:RSI_مرتفع:بولنجر ، افصل بينها بفاصلة.
#   صيغة اختيارية رابعة = فترة RSI (الافتراضي 14)، مثل 10:90:2.0:7  = RSI7 (C4)
#   35:65:2.5  = B2 (57.3%)
#   25:75:2.5  = الأقوى (61.4%)      20:80:2.0 = إضافية (59.9%)      30:70:2.5 = أكثر إشارات (58.2%)
RULES = [
    tuple(float(x) for x in r.split(":"))
    for r in os.environ.get("RULES", "25:75:2.5,20:80:2.0,30:70:2.5").split(",") if r.strip()
]
 
# وضع الانتقاء: ننشر فقط الإشارات التي تتلاقى عندها عدة قواعد و/أو يكون الانحراف شديداً (نتيجة backtest_select)
MIN_AGREE = max(1, int(os.environ.get("MIN_AGREE", "1")))      # أقل عدد قواعد تتفق على الاتجاه نفسه (1 = بلا انتقاء)
MIN_Z = float(os.environ.get("MIN_Z", "0"))                    # أقل |z| لبولنجر (0 = بلا شرط)
 
SUPERSCRIPT = {1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵"}
 
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
log = logging.getLogger("signals")
 
 
# ================= التحليل =================
def rsi(close: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.where(loss != 0)
    out = 100 - 100 / (1 + rs)
    return out.where(~((loss == 0) & (gain > 0)), 100.0)   # لا خسائر إطلاقاً → RSI = 100
 
 
def bb_z(close: pd.Series, period: int = BB_PERIOD) -> pd.Series:
    m = close.rolling(period).mean()
    sd = close.rolling(period).std()
    return (close - m) / sd.where(sd != 0)
 
 
def signal_series(close: pd.Series, rule=None) -> pd.Series:
    """+1 = call ، -1 = put ، 0 = لا إشارة (لكل شمعة)."""
    rule = rule or RULES[0]
    low, high, zmax = rule[:3]
    r = rsi(close, int(rule[3])) if len(rule) > 3 else rsi(close)   # العنصر الرابع (اختياري) = فترة RSI
    z = bb_z(close)
    call = (r < low) & (z < -zmax)
    put = (r > high) & (z > zmax)
    return call.astype(int) - put.astype(int)
 
 
def pooled_backtest(closes: dict, rule=None) -> dict:
    """نسبة نجاح الإشارة تاريخياً مجمّعة على كل الأزواج، لكل اتجاه.
    الدخول عند إغلاق شمعة الإشارة والخروج عند إغلاق الشمعة التالية، دون التعادل."""
    wins = {1: 0, -1: 0}
    total = {1: 0, -1: 0}
    for close in closes.values():
        side = signal_series(close, rule)
        diff = close.shift(-1) - close
        step = close.index.to_series().shift(-1) - close.index.to_series()
        valid = (side != 0) & (step == pd.Timedelta(minutes=CANDLE_MIN)) & diff.notna() & (diff != 0)
        won = (diff * side) > 0
        for s in (1, -1):
            m = valid & (side == s)
            total[s] += int(m.sum())
            wins[s] += int((won & m).sum())
    return {
        ("call" if s == 1 else "put"): ((wins[s] / total[s] * 100) if total[s] else 0.0, total[s])
        for s in (1, -1)
    }
 
 
def decide_result(side: str, entry: float, exit_price: float) -> str:
    if exit_price == entry:
        return "draw"
    won = exit_price > entry if side == "call" else exit_price < entry
    return "win" if won else "loss"
 
 
# ================= البيانات =================
def fetch_candles(pair: str):
    """شموع M5 الحقيقية، بتوقيت UTC (الفهرس = وقت فتح الشمعة)."""
    import yfinance as yf
 
    df = yf.download(
        f"{pair}=X", period="58d", interval="5m", progress=False, auto_adjust=False
    )
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Close"]].dropna()
    df.index = (
        df.index.tz_localize("UTC") if df.index.tz is None else df.index.tz_convert("UTC")
    )
    return df
 
 
def fetch_all(pairs) -> dict:
    """يجلب كل الأزواج بطلب واحد (أسرع بكثير من 27 طلباً منفصلاً)."""
    import yfinance as yf
 
    raw = yf.download(
        [f"{p}=X" for p in pairs], period="58d", interval="5m",
        progress=False, auto_adjust=False, group_by="ticker", threads=True,
    )
    out = {}
    if raw is None or raw.empty:
        return out
    for p in pairs:
        try:
            df = raw[f"{p}=X"][["Open", "High", "Low", "Close"]].dropna()
        except Exception:
            continue
        if df.empty:
            continue
        df.index = df.index.tz_localize("UTC") if df.index.tz is None else df.index.tz_convert("UTC")
        out[p] = df
    return out
 
 
def closed_only(df: pd.DataFrame, now: datetime) -> pd.DataFrame:
    return df[df.index + timedelta(minutes=CANDLE_MIN) <= now]
 
 
# ================= تيليجرام =================
def send_telegram(text: str, reply_to: int | None = None, markup: dict | None = None) -> dict:
    try:
        chat_id = int(CHANNEL_ID)
    except ValueError:
        chat_id = CHANNEL_ID
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_to:
        payload["reply_to_message_id"] = reply_to
    if markup:
        payload["reply_markup"] = markup
    resp = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload, timeout=15
    )
    resp.raise_for_status()
    return resp.json()
 
 
# ================= الحالة =================
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.warning("ملف الحالة تالف، سيتم البدء من جديد")
    return {"pending": [], "last_signal": {}, "daily": {"date": "", "count": 0, "pairs": {}}}
 
 
def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
 
 
def local_time(dt: datetime) -> str:
    return (dt + timedelta(hours=TZ_OFFSET)).strftime("%H:%M:%S")
 
 
# ================= نص الإشارة =================
def pretty_pair(pair: str) -> str:
    return f"{pair[:3]}/{pair[3:]}" if len(pair) == 6 else pair
 
 
def rule_key(rule) -> str:
    return ":".join(f"{x:g}" for x in rule)
 
 
def live_stats(state: dict, key: str, window: int = LIVE_WINDOW):
    rows = [r for r in state.get("first", []) if r.get("rule") == key][-window:]
    return sum(1 for r in rows if r["win"]), len(rows)
 
 
def rule_paused(state: dict, key: str) -> bool:
    """يوقف القاعدة إن كانت نسبتها الحية (أول صفقة فقط) تحت الحد بعد 40 صفقة على الأقل."""
    w, n = live_stats(state, key)
    return n >= 40 and (w / n * 100) < LIVE_MIN
 
 
def rule_name(rule) -> str:
    per = f"{int(rule[3])}" if len(rule) > 3 else ""
    return f"RSI{per} {rule[0]:g}/{rule[1]:g} + Bollinger {rule[2]:g}σ"
 
 
def build_signal_text(pair, side, close_time, entry, step, rate=None, samples=None, strategy=None) -> str:
    digits = 3 if pair.endswith("JPY") else 5
    arrow, word, tend = ("🟢", "CALL ⬆️", "Buy") if side == "call" else ("🔴", "PUT ⬇️", "Sell")
    lines = [f"💳 {pretty_pair(pair)}", f"⏰ {CANDLE_MIN} Minutes"]
    if step > 1:
        lines.append(f"🔁 Compensation {step - 1}")
    lines += [
        f"{arrow} {word}",
        f"🕒 Entry: {local_time(close_time)} ({TZ_LABEL})",
        f"🎯 Entry price: {entry:.{digits}f}",
        f"📈 Trend: {tend}",
    ]
    lines.append(f"⚡ Max: Compensation {MAX_STEPS - 1}" if MAX_STEPS > 1 else "⚡ No compensation")
    if COMPENSATION_SILENT and MAX_STEPS > 1 and step == 1:
        lines.append(f"ℹ️ If it loses, we do not post new messages: the next M5 candle is the same direction (up to {MAX_STEPS - 1} times). The final result is posted when the chain ends.")
    if step == 1:
        lines.append(f"📊 Historical win rate: {rate:.2f}% ({samples} trades)")
        if strategy:
            lines.append(f"🚦 Strategy: {strategy}")
    if MAX_STEPS > 2:
        warn = ("⚠️ Compensation steps need larger and larger amounts: start with a very small amount "
                "(under 0.5% of your balance). A losing streak can wipe the account. No profit is guaranteed.")
    elif MAX_STEPS == 2:
        warn = ("⚠️ The compensation trade needs double the amount: start with a small amount "
                "(under 1% of your balance). A losing chain costs 3x your first amount. No profit is guaranteed.")
    else:
        warn = "⚠️ Trade with a small amount (1–2% of your balance). No profit is guaranteed."
    lines += ["", warn]
    if SHOW_LINK_IN_TEXT and AFFILIATE_LINK and step == 1:
        lines += ["", f"🔗 Register | سجّل الآن (affiliate link, I may earn a commission): {AFFILIATE_LINK}"]
    return "\n".join(lines)
 
 
def record_chain(state: dict, sig: dict, final: str, steps: int, now: datetime) -> None:
    """يسجّل النتيجة النهائية لسلسلة الصفقة (للملخص اليومي)، بما فيها الخسائر."""
    state.setdefault("history", []).append(
        {"ts": now.isoformat(), "pair": sig["pair"], "final": final, "steps": steps}
    )
    state["history"] = state["history"][-2000:]
 
 
# ================= النتائج والتعويض =================
def check_results(state: dict, now: datetime, get_df) -> None:
    still_pending = []
    for sig in list(state["pending"]):
        step = int(sig.get("step", 1))
        open_ts = datetime.fromisoformat(sig["candle_open"])
        result_open = open_ts + timedelta(minutes=CANDLE_MIN)
        ready_at = result_open + timedelta(minutes=CANDLE_MIN, seconds=READY_BUFFER_SEC)
        if now < ready_at:
            still_pending.append(sig)
            continue
 
        df = get_df(sig["pair"])
        row = None
        if df is not None and result_open in df.index:
            row = df.loc[result_open]
        if row is None:
            if now - ready_at > timedelta(hours=1):
                log.warning("تعذر إيجاد سعر الإغلاق لـ %s، تم إسقاط الصفقة", sig["pair"])
            else:
                still_pending.append(sig)
            continue
 
        exit_price = float(row["Close"])
        outcome = decide_result(sig["side"], sig["entry"], exit_price)
        origin = sig.get("origin_id") or sig["message_id"]
        log.info("نتيجة %s (مرحلة %d): %s (دخول %s ← خروج %s)",
                 sig["pair"], step, outcome, sig["entry"], exit_price)
 
        if step == 1 and outcome in ("win", "loss") and not sig.get("recorded"):
            state.setdefault("first", []).append(
                {"rule": sig.get("rule_key", "?"), "win": outcome == "win", "ts": now.isoformat()}
            )
            state["first"] = state["first"][-1500:]
            sig["recorded"] = True
 
        def post_final(text: str, final: str) -> None:
            try:
                if RESULT_AS_REPLY:
                    send_telegram(text, reply_to=origin)
                else:
                    send_telegram(f"{pretty_pair(sig['pair'])} — {text}")
            except Exception as exc:
                log.error("فشل إرسال النتيجة: %s", exc)
                still_pending.append(sig)
                return
            record_chain(state, sig, final, step, now)
 
        if outcome == "win":
            post_final("WIN ✅" + (SUPERSCRIPT.get(step - 1, "") if step > 1 else ""), "win")
            continue
        if outcome == "draw":
            post_final("Draw ➖", "draw")
            continue
 
        # خسارة: إن بقيت محاولات تعويض لا ننشر الخسارة الآن، بل ننتظر نتيجة التعويض
        if step < MAX_STEPS and COMPENSATION_SILENT:
            # تعويض صامت: نتابع السلسلة داخلياً دون نشر أي رسالة، وننشر النتيجة النهائية فقط
            still_pending.append(
                {
                    "pair": sig["pair"],
                    "side": sig["side"],
                    "entry": exit_price,
                    "candle_open": result_open.isoformat(),
                    "message_id": sig.get("message_id"),
                    "origin_id": origin,
                    "rule_key": sig.get("rule_key"),
                    "step": step + 1,
                    "recorded": True,
                }
            )
            log.info("%s: خسارة المرحلة %d، المتابعة بصمت للمرحلة %d", sig["pair"], step, step + 1)
            continue
        if step < MAX_STEPS:
            close_time = result_open + timedelta(minutes=CANDLE_MIN)
            if now - close_time > timedelta(minutes=MAX_DELAY_MIN):
                log.info("%s: تعذر نشر التعويض لأن السعر أصبح قديماً", sig["pair"])
            else:
                try:
                    text = build_signal_text(sig["pair"], sig["side"], close_time, exit_price, step + 1)
                    resp = send_telegram(text, reply_to=origin if RESULT_AS_REPLY else None, markup=REGISTER_MARKUP)
                    still_pending.append(
                        {
                            "pair": sig["pair"],
                            "side": sig["side"],
                            "entry": exit_price,
                            "candle_open": result_open.isoformat(),
                            "message_id": resp.get("result", {}).get("message_id"),
                            "origin_id": origin,
                            "rule_key": sig.get("rule_key"),
                            "step": step + 1,
                        }
                    )
                    log.info("تم نشر تعويض %d لـ %s", step, sig["pair"])
                    continue
                except Exception as exc:
                    log.error("فشل نشر التعويض: %s", exc)
        post_final("Loss 💔", "loss")   # كل المحاولات خسرت (أو تعذر التعويض): الخسارة تُنشر ولا تُخفى
    state["pending"] = still_pending
 
 
# ================= الإشارات الجديدة =================
def publish_signals(state: dict, now: datetime, get_df) -> None:
    if SEQUENTIAL and len(state["pending"]) >= MAX_PENDING:
        log.info("وضع التسلسل: %d صفقة مفتوحة (الحد %d)، بانتظار النتائج", len(state["pending"]), MAX_PENDING)
        return
    today = (now + timedelta(hours=TZ_OFFSET)).strftime("%Y-%m-%d")
    if state["daily"].get("date") != today:
        state["daily"] = {"date": today, "count": 0, "pairs": {}}
    daily = state["daily"]
    daily.setdefault("pairs", {})
 
    closes = {}
    for pair in PAIRS:
        df = get_df(pair)
        if df is None or len(df) < BB_PERIOD * 3:
            log.info("%s: لا توجد بيانات كافية من مصدر الأسعار", pair)
            continue
        closes[pair] = df["Close"].astype(float)
    if not closes:
        return
 
    stats = {}
    for rule in RULES:
        stats[rule] = pooled_backtest(closes, rule)
        log.info("القاعدة %s | النسبة التاريخية المجمّعة: call %.1f%% (%d) | put %.1f%% (%d)",
                 ":".join(f"{x:g}" for x in rule),
                 stats[rule]["call"][0], stats[rule]["call"][1],
                 stats[rule]["put"][0], stats[rule]["put"][1])
 
    for rule in RULES:
        w, n = live_stats(state, rule_key(rule))
        if n:
            log.info("النسبة الحية للقاعدة %s: %d/%d (%.0f%%)%s", rule_key(rule), w, n,
                     w / n * 100, " — موقوفة" if rule_paused(state, rule_key(rule)) else "")
 
    busy = {s["pair"] for s in state["pending"]}
    pairs = list(closes)
    random.shuffle(pairs)
 
    candidates = []
    for pair in pairs:
        if pair in busy:
            continue
        if daily["pairs"].get(pair, 0) >= MAX_PER_PAIR_PER_DAY:
            continue
 
        close = closes[pair]
        last_open = close.index[-1]
        close_time = last_open + timedelta(minutes=CANDLE_MIN)
        if now - close_time > timedelta(minutes=MAX_DELAY_MIN):
            log.info("%s: آخر شمعة قديمة (السوق مغلق أو تأخر التشغيل)", pair)
            continue
 
        last_sig = state["last_signal"].get(pair)
        if last_sig and now - datetime.fromisoformat(last_sig) < timedelta(minutes=COOLDOWN_MIN):
            continue
 
        best = None
        agree = {1: 0, -1: 0}
        for rule in RULES:
            s0 = int(signal_series(close, rule).iloc[-1])
            if s0:
                agree[s0] += 1          # تلاقي القواعد (حتى الموقوفة تُحسب كدليل)
        for rule in RULES:
            if rule_paused(state, rule_key(rule)):
                continue
            s_ = int(signal_series(close, rule).iloc[-1])
            if s_ == 0:
                continue
            side = "call" if s_ == 1 else "put"
            rate, samples = stats[rule][side]
            if samples < MIN_SAMPLES or rate <= MIN_FORECAST:
                log.info("%s: إشارة %s مرفوضة (نسبة تاريخية %.1f%% من %d صفقة)", pair, side, rate, samples)
                continue
            if best is None or rate > best[1]:
                best = (side, rate, samples, rule)
        if best is None:
            log.info("%s: RSI=%.1f z=%.2f (لا توجد إشارة الآن)",
                     pair, rsi(close).iloc[-1], bb_z(close).iloc[-1])
            continue
        side, rate, samples, rule_used = best
        sign = 1 if side == "call" else -1
        zlast = abs(float(bb_z(close).iloc[-1]))
        if agree[sign] < MIN_AGREE or zlast < MIN_Z:
            log.info("%s: إشارة %s مرفوضة بالانتقاء (قواعد متفقة %d/%d، |z|=%.2f/%.2f)",
                     pair, side, agree[sign], MIN_AGREE, zlast, MIN_Z)
            continue
 
        candidates.append(
            {
                "pair": pair, "side": side, "rate": rate, "samples": samples, "rule": rule_used,
                "entry": float(close.iloc[-1]), "last_open": last_open,
                "close_time": close_time, "strength": abs(float(bb_z(close).iloc[-1])),
            }
        )
 
    candidates.sort(key=lambda c: c["strength"], reverse=True)   # الأكثر تطرفاً أولاً
    published = 0
    free_slots = MAX_PENDING - len(state["pending"])   # الخانات الفارغة قبل بدء النشر
    for c in candidates:
        if daily["count"] >= MAX_SIGNALS_PER_DAY:
            log.info("تم بلوغ الحد اليومي للإشارات")
            break
        if published >= MAX_NEW_PER_RUN or (SEQUENTIAL and published >= free_slots):
            break
 
        text = build_signal_text(
            c["pair"], c["side"], c["close_time"], c["entry"], 1, c["rate"], c["samples"], rule_name(c["rule"])
        )
        try:
            resp = send_telegram(text, markup=REGISTER_MARKUP)
        except Exception as exc:
            log.error("فشل نشر إشارة %s: %s", c["pair"], exc)
            continue
 
        state["pending"].append(
            {
                "pair": c["pair"],
                "side": c["side"],
                "entry": c["entry"],
                "candle_open": c["last_open"].isoformat(),
                "message_id": resp.get("result", {}).get("message_id"),
                "origin_id": resp.get("result", {}).get("message_id"),
                "rule_key": rule_key(c["rule"]),
                "step": 1,
            }
        )
        state["last_signal"][c["pair"]] = now.isoformat()
        daily["count"] += 1
        daily["pairs"][c["pair"]] = daily["pairs"].get(c["pair"], 0) + 1
        published += 1
        log.info("تم نشر إشارة %s %s (%.1f%%)", c["pair"], c["side"], c["rate"])
 
 
# ================= الملخص اليومي =================
def build_summary_text(items: list, day_label: str, live_lines: list | None = None) -> str:
    first = sum(1 for i in items if i["final"] == "win" and i["steps"] == 1)
    comp = sum(1 for i in items if i["final"] == "win" and i["steps"] > 1)
    lost = sum(1 for i in items if i["final"] == "loss")
    draw = sum(1 for i in items if i["final"] == "draw")
    decided = first + comp + lost
    rate = f"{(first + comp) / decided * 100:.0f}%" if decided else "-"
    rate1 = f"{first / decided * 100:.0f}%" if decided else "-"
    live = []
    if live_lines:
        live = ["", "📡 Live first-trade win rate per strategy | النسبة الحية لكل استراتيجية:"] + live_lines
    return "\n".join([
        f"📊 Daily Summary | ملخص اليوم — {day_label}",
        "",
        f"Finished signals | إشارات منتهية: {len(items)}",
        f"✅ Wins (first trade) | ربح من الصفقة الأولى: {first}",
        f"🔁 Wins after compensation | ربح بعد التعويض: {comp}",
        f"💔 Losses (after compensation) | خسارة بعد التعويض: {lost}",
        f"➖ Draws | تعادل: {draw}",
        "",
        f"📈 Overall win rate | نسبة الربح الإجمالية: {rate}",
        f"🎯 First-trade win rate | نسبة الربح من الصفقة الأولى: {rate1}",
    ] + live + [
        "",
        "ℹ️ Real numbers, losses included. Compensation needs a larger stake, and a loss after it is larger.",
        "ℹ️ أرقام حقيقية وتشمل الخسائر. التعويض يتطلب مبلغاً أكبر، والخسارة بعده أكبر.",
        "",
        "📌 Results are computed automatically from market prices and may differ slightly from your platform's prices. They are not real account results.",
        "📌 النتائج محسوبة تلقائياً من أسعار السوق، وقد تختلف قليلاً عن أسعار منصتك. ليست نتائج حسابات حقيقية.",
        "",
        "⚠️ Trade with a small amount. No profit is guaranteed.",
        "⚠️ تداول بمبلغ صغير ولا ضمان للأرباح.",
    ])
 
 
def maybe_post_summary(state: dict, now: datetime) -> None:
    due = now.replace(hour=SUMMARY_HOUR_UTC, minute=0, second=0, microsecond=0)
    if now < due:
        return
    last = state.get("last_summary", "")
    if last and datetime.fromisoformat(last) >= due:
        return
    since = datetime.fromisoformat(last) if last else due - timedelta(days=1)
    items = [h for h in state.get("history", []) if since < datetime.fromisoformat(h["ts"]) <= now]
    if not items:
        state["last_summary"] = now.isoformat()
        log.info("لا توجد نتائج للملخص اليومي")
        return
    label = (now + timedelta(hours=1)).strftime("%d/%m/%Y")
    try:
        live_lines = []
        for rule in RULES:
            w, n = live_stats(state, rule_key(rule), 100)
            if n >= 10:
                live_lines.append(f"• {rule_name(rule)}: {w / n * 100:.0f}% ({n})")
        send_telegram(build_summary_text(items, label, live_lines))
        state["last_summary"] = now.isoformat()
        log.info("تم نشر الملخص اليومي (%d إشارة)", len(items))
    except Exception as exc:
        log.error("فشل نشر الملخص: %s", exc)
 
 
# ================= التوقعات (تحليل وليس إشارات دخول) =================
MARKET_NOTICES = os.environ.get("MARKET_NOTICES", "0").strip() == "1"
 
 
def maybe_post_market_notice(state: dict, now: datetime) -> None:
    """رسالة عند إغلاق السوق (الجمعة مساءً) وأخرى عند إعادة فتحه (الأحد مساءً)."""
    if not MARKET_NOTICES:
        return
    today = now.strftime("%Y-%m-%d")
    if now.weekday() == 4 and now.hour >= 22 and state.get("notice_close") != today:
        text = (
            "🔒 أُغلق سوق الفوركس لهذا الأسبوع.\n"
            "⏸ توقّفت الإشارات حتى إعادة فتح السوق مساء الأحد (حوالي 22:00 UTC / 23:00 بتوقيت الجزائر).\n"
            "📚 خلال العطلة: راجع دروس القناة وسجّل نتائج الأسبوع في سجلّك.\n"
            "⚠️ لا تتداول أصول OTC بناءً على هذه الإشارات: تحليلنا للأسواق الحقيقية فقط."
        )
        try:
            send_telegram(text)
            state["notice_close"] = today
            log.info("تم نشر إشعار إغلاق السوق")
        except Exception as exc:
            log.error("فشل إشعار الإغلاق: %s", exc)
    elif now.weekday() == 6 and now.hour >= 22 and state.get("notice_open") != today:
        text = "🔓 عاد سوق الفوركس للعمل. تُستأنف الإشارات الآن. تذكّر: مبلغ صغير وبلا وعود بربح مضمون."
        try:
            send_telegram(text)
            state["notice_open"] = today
            log.info("تم نشر إشعار فتح السوق")
        except Exception as exc:
            log.error("فشل إشعار الفتح: %s", exc)
 
 
def market_open(now: datetime) -> bool:
    wd, h = now.weekday(), now.hour
    if wd == 5:
        return False
    if wd == 6 and h < 22:
        return False
    if wd == 4 and h >= 22:
        return False
    return True
 
 
def session_of(hour_utc: int) -> str:
    if hour_utc < 6:
        return "Asia 🌏"
    if hour_utc < 12:
        return "Europe 🌍"
    if hour_utc < 18:
        return "New York 🌎"
    return "Late session 🌙"
 
 
def analyze_pair(df: pd.DataFrame, pair: str):
    """تحليل بقواعد واضحة: اتجاه + دعم/مقاومة من نقطة ارتكاز أمس + RSI ساعة."""
    close = df["Close"].astype(float)
    high = df["High"].astype(float) if "High" in df else close
    low = df["Low"].astype(float) if "Low" in df else close
    h1 = close.resample("1h").last().dropna()
    if len(h1) < 60:
        return None
    ema20, ema50 = h1.ewm(span=20, adjust=False).mean(), h1.ewm(span=50, adjust=False).mean()
    r = float(rsi(h1).iloc[-1])
    price = float(close.iloc[-1])
    day = pd.DataFrame({"h": high.resample("1D").max(), "l": low.resample("1D").min(),
                        "c": close.resample("1D").last()}).dropna()
    if len(day) < 2:
        return None
    prev = day.iloc[-2]
    piv = (prev["h"] + prev["l"] + prev["c"]) / 3
    r1, s1 = 2 * piv - prev["l"], 2 * piv - prev["h"]
    score = 0
    score += 1 if price > ema50.iloc[-1] else -1
    score += 1 if ema20.iloc[-1] > ema50.iloc[-1] else -1
    score += 1 if r > 55 else (-1 if r < 45 else 0)
    score += 1 if price > piv else -1
    bias = "Bullish" if score >= 2 else ("Bearish" if score <= -2 else "Neutral")
    pip = 0.01 if pair.endswith("JPY") else 0.0001
    digits = 3 if pair.endswith("JPY") else 5
    rng = float((h1.diff().abs().rolling(14).mean().iloc[-1]) / pip)
    return {"pair": pair, "bias": bias, "price": price, "rsi": r, "s1": float(s1),
            "r1": float(r1), "rng": rng, "digits": digits}
 
 
def evaluate_forecasts(state: dict, now: datetime, get_df) -> None:
    """يقيّم التوقعات القديمة: هل تحرك السعر في الاتجاه المتوقع بعد FORECAST_CHECK_H ساعات؟"""
    keep = []
    for e in state.get("fc", []):
        ts = datetime.fromisoformat(e["ts"])
        if now - ts < timedelta(hours=FORECAST_CHECK_H):
            keep.append(e)
            continue
        df = get_df(e["pair"])
        if df is None or df.empty or not market_open(now):
            if now - ts < timedelta(hours=48):
                keep.append(e)
            continue
        price = float(df["Close"].iloc[-1])
        if price != e["price"]:
            ok = (price > e["price"]) == (e["bias"] == "Bullish")
            state.setdefault("fc_scored", []).append({"ok": ok, "ts": now.isoformat()})
    state["fc"] = keep[-300:]
    state["fc_scored"] = state.get("fc_scored", [])[-300:]
 
 
def forecast_text(state: dict, session: str, rows: list) -> str:
    icon = {"Bullish": "📈", "Bearish": "📉", "Neutral": "➖"}
    lines = [f"📡 Market Forecast | توقعات السوق — {session}", ""]
    for a in rows:
        d = a["digits"]
        lines.append(
            f"{pretty_pair(a['pair'])} {icon[a['bias']]} {a['bias']}\n"
            f"   S {a['s1']:.{d}f} | R {a['r1']:.{d}f} | RSI {a['rsi']:.0f} | ~{a['rng']:.0f} pips/h"
        )
    sc = state.get("fc_scored", [])[-50:]
    if len(sc) >= 10:
        lines += ["", f"🎯 Accuracy of our last {len(sc)} forecasts | دقة آخر {len(sc)} توقعاً: "
                      f"{sum(1 for x in sc if x['ok']) / len(sc) * 100:.0f}%"]
    lines += [
        "",
        "ℹ️ Rule-based analysis (trend + pivot + RSI), not a guarantee or financial advice.",
        "ℹ️ تحليل بقواعد واضحة وليس ضماناً ولا نصيحة استثمارية.",
    ]
    return "\n".join(lines)
 
 
def maybe_post_forecast(state: dict, now: datetime, get_df) -> None:
    if now.hour % FORECAST_EVERY_H != 0 or now.minute >= 15 or not market_open(now):
        return
    slot = now.replace(minute=0, second=0, microsecond=0).isoformat()
    if state.get("last_forecast") == slot:
        return
    evaluate_forecasts(state, now, get_df)
    session = session_of(now.hour)
    rows = []
    for pair in SESSION_PAIRS[session].split(","):
        df = get_df(pair)
        if df is None or df.empty:
            continue
        if now - (df.index[-1] + timedelta(minutes=CANDLE_MIN)) > timedelta(minutes=20):
            continue
        a = analyze_pair(df, pair)
        if a:
            rows.append(a)
    if len(rows) < 3:
        log.info("التوقعات: بيانات غير كافية، تم التخطي")
        return
    try:
        send_telegram(forecast_text(state, session, rows))
    except Exception as exc:
        log.error("فشل نشر التوقعات: %s", exc)
        return
    state["last_forecast"] = slot
    for a in rows:
        if a["bias"] != "Neutral":
            state.setdefault("fc", []).append(
                {"pair": a["pair"], "bias": a["bias"], "price": a["price"], "ts": now.isoformat()}
            )
    log.info("تم نشر توقعات %s (%d زوجاً)", session, len(rows))
 
 
# ================= الدروس التعليمية (دورتان، كل درس بصورة) =================
LESSON_HOURS = [int(x) for x in os.environ.get("LESSON_HOURS", "7,10,13,16,19").split(",") if x.strip()]
ENABLE_SIGNALS = os.environ.get("ENABLE_SIGNALS", "1").strip() == "1"
ENABLE_FORECASTS = os.environ.get("ENABLE_FORECASTS", "1").strip() == "1"
LESSONS_FILE = Path(os.environ.get("LESSONS_FILE", "lessons.json"))
COURSE_NAMES = {1: "الدورة 1: التداول والسوق", 2: "الدورة 2: التحليل والاستراتيجيات", 3: "الدورة 3: قراءة الإشارات وإدارة المخاطر"}
SIGNALS_LINK = os.environ.get("SIGNALS_LINK", "").strip()   # رابط قناة الصفقات (اختياري): يضيف زراً تحت كل درس
 
 
def lesson_text(lesson: dict, total_in_course: int) -> str:
    return (
        f"🎓 {COURSE_NAMES.get(lesson['course'], 'دورة')}\n"
        f"📘 الدرس {lesson['n']}/{total_in_course}: {lesson['title']}\n\n"
        f"{lesson['body']}\n\n"
        "💡 تدرّب أولاً على حساب تجريبي مجاني.\n"
        + (f"📡 انضم لقناة التوصيات والصفقات (فوركس + Quotex) مجاناً، والنتائج تُنشر ربحاً أو خسارة:\n{SIGNALS_LINK}\n\n" if SIGNALS_LINK else "")
        + "⚠️ التداول عالي المخاطرة وقد تخسر مبلغ الصفقة كاملاً. محتوى تعليمي وليس نصيحة مالية."
    )[:1020]
 
 
def send_photo(photo_path: str, caption: str, markup: dict | None = None) -> dict:
    try:
        chat_id = int(CHANNEL_ID)
    except ValueError:
        chat_id = CHANNEL_ID
    data = {"chat_id": str(chat_id), "caption": caption}
    if markup:
        data["reply_markup"] = json.dumps(markup)
    with open(photo_path, "rb") as f:
        resp = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            data=data, files={"photo": f}, timeout=30,
        )
    resp.raise_for_status()
    return resp.json()
 
 
def render_lesson_image(name: str) -> str | None:
    try:
        import lesson_images
        fn = lesson_images.IMAGES.get(name)
        if fn is None:
            return None
        out = f"/tmp/lesson_{name}.png"
        fn(out)
        return out
    except Exception as exc:
        log.warning("تعذر رسم صورة الدرس %s: %s", name, exc)
        return None
 
 
def maybe_post_lesson(state: dict, now: datetime) -> None:
    if now.hour not in LESSON_HOURS:
        return
    slot = now.strftime("%Y-%m-%dT%H")
    info = state.setdefault("lessons2", {"c1": 0, "c2": 0, "c3": 0, "turn": 0, "last_slot": ""})
    if info.get("last_slot") == slot:
        return
    if not LESSONS_FILE.exists():
        log.error("ملف الدروس غير موجود: %s", LESSONS_FILE)
        return
    log.info("موعد درس: الساعة %s UTC، جاري النشر...", now.hour)
    try:
        lessons = json.loads(LESSONS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        log.error("تعذر قراءة الدروس: %s", exc)
        return
    courses = (1, 2, 3)
    by_course = {c: sorted([x for x in lessons if x["course"] == c], key=lambda x: x["n"]) for c in courses}
    avail = [c for c in courses if int(info.get(f"c{c}", 0)) < len(by_course[c])]
    shift = int(info.get("turn", 0)) % len(courses)
    order = (list(courses[shift:]) + list(courses[:shift]))
    chosen = None
    for c in order:
        idx = int(info.get(f"c{c}", 0))
        if idx < len(by_course[c]):
            chosen = (c, idx)
            break
    if chosen is None:
        log.info("انتهت الدروس المتاحة، أضف ملف دروس جديد")
        return
    c, idx = chosen
    lesson = by_course[c][idx]
    caption = lesson_text(lesson, len(by_course[c]))
    rows = [[{"text": "🎓 افتح حساباً تجريبياً مجاناً", "url": DEMO_LINK or AFFILIATE_LINK}]]
    if SIGNALS_LINK:
        rows.append([{"text": "📡 انضم لقناة التوصيات والصفقات مجاناً", "url": SIGNALS_LINK}])
    markup = {"inline_keyboard": rows}
    try:
        img = render_lesson_image(lesson.get("img", ""))
        if img:
            send_photo(img, caption, markup)
        else:
            send_telegram(caption, markup=markup)
    except Exception as exc:
        log.error("فشل نشر الدرس: %s", exc)
        return
    info[f"c{c}"] = idx + 1
    info["turn"] = int(info.get("turn", 0)) + 1
    info["last_slot"] = slot
    log.info("نُشر الدرس %s من الدورة %s", lesson["n"], c)
 
 
 
# ================= وضع نهاية الأسبوع: ملخص أسبوعي + منشورات تعليمية =================
WEEKEND_MODE = os.environ.get("WEEKEND_MODE", "0").strip() == "1"
WEEKLY_SUMMARY = os.environ.get("WEEKLY_SUMMARY", "0").strip() == "1"
WEEKLY_HOUR_UTC = int(os.environ.get("WEEKLY_HOUR_UTC", "21"))
WEEKEND_POSTS_FILE = Path(os.environ.get("WEEKEND_POSTS_FILE", "weekend_posts.json"))
WEEKEND_SAT_HOURS = [int(x) for x in os.environ.get("WEEKEND_SAT_HOURS", "8,13,18").split(",") if x.strip()]
WEEKEND_SUN_HOURS = [int(x) for x in os.environ.get("WEEKEND_SUN_HOURS", "9,14").split(",") if x.strip()]
PREOPEN_HOUR = int(os.environ.get("PREOPEN_HOUR", "20"))
WEEKEND_GRACE_H = 3      # لا ننشر منشوراً فاته موعده بأكثر من 3 ساعات
 
DAY_AR = {0: "الاثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة"}
 
 
def build_weekly_text(items: list, label: str) -> str:
    first = sum(1 for i in items if i["final"] == "win" and i["steps"] == 1)
    comp = sum(1 for i in items if i["final"] == "win" and i["steps"] > 1)
    lost = sum(1 for i in items if i["final"] == "loss")
    draw = sum(1 for i in items if i["final"] == "draw")
    decided = first + comp + lost
    rate = f"{(first + comp) / decided * 100:.0f}%" if decided else "-"
    rate1 = f"{first / decided * 100:.0f}%" if decided else "-"
    per_day: dict = {}
    for i in items:
        d = datetime.fromisoformat(i["ts"]).weekday()
        per_day.setdefault(d, []).append(i)
    day_lines = []
    for d in sorted(per_day):
        if d not in DAY_AR:
            continue
        g = per_day[d]
        f_ = sum(1 for i in g if i["final"] == "win" and i["steps"] == 1)
        l_ = sum(1 for i in g if i["final"] == "loss")
        dec = f_ + sum(1 for i in g if i["final"] == "win" and i["steps"] > 1) + l_
        r1 = f"{f_ / dec * 100:.0f}%" if dec else "-"
        day_lines.append(f"• {DAY_AR[d]}: {len(g)} إشارة | ربح من الأولى {r1} | خسائر كاملة {l_}")
    return "\n".join([
        f"📅 Weekly Summary | ملخص الأسبوع — {label}",
        "",
        f"Finished signals | إشارات منتهية: {len(items)}",
        f"✅ Wins (first trade) | ربح من الصفقة الأولى: {first}",
        f"🔁 Wins after compensation | ربح بعد التعويض: {comp}",
        f"💔 Losses (after compensation) | خسارة بعد التعويض: {lost}",
        f"➖ Draws | تعادل: {draw}",
        "",
        f"📈 Overall win rate | النسبة الإجمالية: {rate}",
        f"🎯 First-trade win rate | الربح من الصفقة الأولى: {rate1}",
        "",
        "🗓 تفصيل الأيام:",
    ] + day_lines + [
        "",
        "ℹ️ أرقام حقيقية وتشمل الخسائر. النتائج محسوبة من أسعار السوق وليست حساباً حقيقياً. التعويض يتطلب مبلغاً أكبر، والخسارة بعده أكبر.",
        "🔒 السوق مغلق حتى مساء الأحد. لا ضمان للأرباح والتداول فيه مخاطرة عالية.",
    ])
 
 
def maybe_post_weekly_summary(state: dict, now: datetime) -> None:
    if not WEEKLY_SUMMARY or now.weekday() != 4 or now.hour < WEEKLY_HOUR_UTC or now.hour >= 22:
        return
    key = now.strftime("%G-W%V")
    if state.get("weekly_posted") == key:
        return
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    start = monday - timedelta(hours=2)          # الأحد 22:00 UTC (فتح السوق)
    items = [h for h in state.get("history", []) if start < datetime.fromisoformat(h["ts"]) <= now]
    if not items:
        state["weekly_posted"] = key
        return
    label = f"{(monday + timedelta(hours=1)).strftime('%d/%m')} – {(now + timedelta(hours=1)).strftime('%d/%m/%Y')}"
    try:
        send_telegram(build_weekly_text(items, label))
        state["weekly_posted"] = key
        log.info("تم نشر الملخص الأسبوعي (%d إشارة)", len(items))
    except Exception as exc:
        log.error("فشل الملخص الأسبوعي: %s", exc)
 
 
def _load_weekend_posts() -> dict:
    try:
        return json.loads(WEEKEND_POSTS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        log.error("تعذّر قراءة %s: %s", WEEKEND_POSTS_FILE, exc)
        return {}
 
 
def _weekend_markup() -> dict | None:
    row = []
    if LESSONS_LINK:
        row.append({"text": "🎓 قناة الدروس المجانية", "url": LESSONS_LINK})
    if DEMO_LINK:
        row.append({"text": "🎮 حساب تجريبي مجاني", "url": DEMO_LINK})
    return {"inline_keyboard": [row]} if row else None
 
 
def maybe_post_weekend(state: dict, now: datetime) -> None:
    """منشورات تعليمية في عطلة السوق (السبت والأحد قبل الفتح) لتبقى القناة حيّة، بلا إشارات."""
    if not WEEKEND_MODE or market_open(now):
        return
    wd, hour = now.weekday(), now.hour
    if wd == 5:
        slots, kind = WEEKEND_SAT_HOURS, "post"
    elif wd == 6 and hour < 22:
        slots, kind = WEEKEND_SUN_HOURS, "post"
    else:
        return
    date = now.strftime("%Y-%m-%d")
    posted = state.setdefault("weekend_posted", [])
    data = _load_weekend_posts()
    pool = data.get("posts", [])
    if wd == 6 and hour >= PREOPEN_HOUR and f"{date}@pre" not in posted and data.get("pre_open"):
        n = state.get("pre_idx", 0)
        text = data["pre_open"][n % len(data["pre_open"])]["text"]
        try:
            send_telegram(text, markup=_weekend_markup())
            posted.append(f"{date}@pre")
            state["pre_idx"] = n + 1
            state["weekend_posted"] = posted[-30:]
            log.info("تم نشر منشور ما قبل الفتح")
        except Exception as exc:
            log.error("فشل منشور ما قبل الفتح: %s", exc)
        return
    if not pool:
        return
    for h in slots:
        slot = f"{date}@{h}"
        if slot in posted or not (h <= hour < h + WEEKEND_GRACE_H):
            continue
        n = state.get("weekend_idx", 0)
        post = pool[n % len(pool)]
        try:
            send_telegram(post["text"], markup=_weekend_markup())
            posted.append(slot)
            state["weekend_idx"] = n + 1
            state["weekend_posted"] = posted[-30:]
            log.info("تم نشر منشور العطلة: %s", post.get("title", ""))
        except Exception as exc:
            log.error("فشل منشور العطلة: %s", exc)
        return
 
 
def main() -> None:
    if not BOT_TOKEN or not CHANNEL_ID:
        log.error("BOT_TOKEN و CHANNEL_ID مطلوبان في متغيرات البيئة")
        sys.exit(1)
 
    now = datetime.now(timezone.utc)
    state = load_state()
    state.setdefault("history", [])
    cache: dict = {}
 
    bulk = {"loaded": False}
 
    def get_df(pair: str):
        if not bulk["loaded"]:
            bulk["loaded"] = True
            try:
                for p, df in fetch_all(PAIRS).items():
                    cache[p] = closed_only(df, now)
            except Exception as exc:
                log.error("فشل الجلب المجمّع: %s", exc)
        if cache.get(pair) is None:
            try:
                raw = fetch_candles(pair)
            except Exception as exc:
                log.error("فشل جلب بيانات %s: %s", pair, exc)
                raw = None
            cache[pair] = closed_only(raw, now) if raw is not None else None
        return cache[pair]
 
    try:
        check_results(state, now, get_df)
        maybe_post_summary(state, now)
        if ENABLE_FORECASTS:
            maybe_post_forecast(state, now, get_df)
        maybe_post_lesson(state, now)
        maybe_post_weekly_summary(state, now)
        maybe_post_market_notice(state, now)
        maybe_post_weekend(state, now)
        if ENABLE_SIGNALS:
            publish_signals(state, now, get_df)
    finally:
        save_state(state)
 
 
if __name__ == "__main__":
    main()
 
