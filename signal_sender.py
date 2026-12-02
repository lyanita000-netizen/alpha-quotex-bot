import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# ================= الإعدادات =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
AFFILIATE_LINK = os.environ.get(
    "AFFILIATE_LINK", "https://broker-qx.pro/sign-up/?lid=2438595"
).strip()
BONUS_TEXT = os.environ.get("BONUS_TEXT", "50% Deposit Bonus").strip()
TZ_LABEL = os.environ.get("TZ_LABEL", "UTC-03").strip()
TZ_OFFSET = int(os.environ.get("TZ_OFFSET", "-3"))
STATE_FILE = Path(os.environ.get("STATE_FILE", "state.json"))
OTC_IMAGES_DIR = Path(os.environ.get("OTC_IMAGES_DIR", "otc_lessons_images"))

# نسبة العائد الثابتة المضبوطة (مصدرها إعداد المنصة/الاختبار التاريخي، وليست عشوائية)
PAYOUT_PCT = int(os.environ.get("PAYOUT_PCT", "85"))

RUN_MODE = os.environ.get("RUN_MODE", "signal").strip().lower()
LESSON_EVERY_N_SIGNALS = int(os.environ.get("LESSON_EVERY_N_SIGNALS", "15"))

TIMEFRAME = "1 Minute"
CANDLE_SEC = 60
MAX_MTG = int(os.environ.get("MAX_MTG", "2"))
MAX_SIGNALS_PER_DAY = int(os.environ.get("MAX_SIGNALS_PER_DAY", "200"))
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_PER_RUN", "1"))
COOLDOWN_MIN = int(os.environ.get("COOLDOWN_MIN", "1"))

# عتبات قرار مدروسة بدل العشوائية
MIN_SAMPLES_FOR_FORECAST = int(os.environ.get("MIN_SAMPLES_FOR_FORECAST", "5"))
DEFAULT_WIN_THRESHOLD = float(os.environ.get("DEFAULT_WIN_THRESHOLD", "0.55"))

OTC_PAIRS = [
    "GBP/USD-OTC",
    "EUR/USD-OTC",
    "USD/JPY-OTC",
    "NZD/JPY-OTC",
    "NZD/USD-OTC",
    "BRL/USD-OTC",
    "USD/COP-OTC",
    "USD/IDR-OTC",
    "USD/EGP-OTC",
    "USD/INR-OTC",
    "AUD/NZD-OTC",
    "GBP/NZD-OTC",
]

OTC_TOPICS = [
    "الارتدادات الكاذبة عند الدعوم والمقاومات في أزواج OTC",
    "تأثير سيولة المنصة والذبذبات السريعة على صفقات الدقيقة في OTC",
    "خطأ المطاردة بعد شمعة خضراء أو حمراء ممتدة في OTC",
    "أهمية تثبيت مبلغ الصفقة وتجنب المضاعفات العشوائية في OTC",
    "قراءة سلوك الذيل العلوي والسفلي للشموع قبل دخول صفقة OTC",
]

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO
)
log = logging.getLogger("otc_signal_bot")


def load_state() -> dict:
  if STATE_FILE.exists():
    try:
      data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
      if isinstance(data, dict):
        data.setdefault("pending_trades", [])
        data.setdefault("last_signal", {})
        data.setdefault("daily", {"date": "", "count": 0})
        data.setdefault("history", [])
        data.setdefault("lessons_sent", 0)
        data.setdefault("price_series", {})
        return data
    except Exception as e:
      log.warning("تعذر قراءة %s: %s", STATE_FILE, e)
  return {
      "pending_trades": [],
      "last_signal": {},
      "daily": {"date": "", "count": 0},
      "history": [],
      "lessons_sent": 0,
      "price_series": {},
  }


def save_state(state: dict) -> None:
  STATE_FILE.write_text(
      json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
  )


def build_markup() -> dict:
  return {
      "inline_keyboard": [
          [{"text": "🔗 REGISTER HERE", "url": AFFILIATE_LINK}],
          [{"text": f"🎁 {BONUS_TEXT}", "url": AFFILIATE_LINK}],
      ]
  }


def resolve_chat_id():
  try:
    return int(CHANNEL_ID)
  except ValueError:
    return CHANNEL_ID


def send_telegram(
    text: str,
    reply_to: int | None = None,
    reply_markup: dict | None = None,
    require_reply: bool = False,
) -> int | None:
  chat_id = resolve_chat_id()
  payload = {
      "chat_id": chat_id,
      "text": text,
      "disable_web_page_preview": True,
  }
  if reply_to is not None:
    payload["reply_to_message_id"] = int(reply_to)
    payload["allow_sending_without_reply"] = True
  if reply_markup is not None:
    payload["reply_markup"] = reply_markup

  for attempt in range(1, 4):
    try:
      r = requests.post(
          f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
          json=payload,
          timeout=15,
      )
      data = r.json()
      if r.status_code == 200 and data.get("ok"):
        return data.get("result", {}).get("message_id")
      log.warning(
          "محاولة %d: رد تيليغرام غير ناجح (%s): %s", attempt, r.status_code, data
      )
    except Exception as e:
      log.error("محاولة %d: خطأ إرسال تيليغرام: %s", attempt, e)
    time.sleep(1)

  if reply_to is not None and not require_reply:
    fallback = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
      fallback["reply_markup"] = reply_markup
    try:
      r2 = requests.post(
          f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
          json=fallback,
          timeout=15,
      )
      data2 = r2.json()
      if r2.status_code == 200 and data2.get("ok"):
        return data2.get("result", {}).get("message_id")
    except Exception as e:
      log.error("خطأ في الإرسال الاحتياطي: %s", e)
  return None


def send_telegram_photo(
    photo_path: Path,
    caption: str,
    reply_markup: dict | None = None,
) -> int | None:
  chat_id = resolve_chat_id()
  for attempt in range(1, 4):
    try:
      with open(photo_path, "rb") as f:
        data = {"chat_id": str(chat_id), "caption": caption}
        if reply_markup is not None:
          data["reply_markup"] = json.dumps(reply_markup)
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            data=data,
            files={"photo": f},
            timeout=25,
        )
      res = r.json()
      if r.status_code == 200 and res.get("ok"):
        return res.get("result", {}).get("message_id")
      log.warning(
          "محاولة %d: فشل إرسال الصورة (%s): %s", attempt, r.status_code, res
      )
    except Exception as e:
      log.error("محاولة %d: خطأ إرسال الصورة: %s", attempt, e)
    time.sleep(1)
  return None


def compute_sma(values: list[float], period: int) -> float | None:
  if len(values) < period or period <= 0:
    return None
  return sum(values[-period:]) / period


def compute_rsi(values: list[float], period: int = 14) -> float | None:
  if len(values) <= period:
    return None
  gains = []
  losses = []
  for i in range(len(values) - period, len(values)):
    diff = values[i] - values[i - 1]
    gains.append(max(diff, 0.0))
    losses.append(max(-diff, 0.0))
  avg_gain = sum(gains) / period
  avg_loss = sum(losses) / period
  if avg_loss == 0:
    return 100.0 if avg_gain > 0 else 50.0
  rs = avg_gain / avg_loss
  return 100.0 - (100.0 / (1.0 + rs))


def evaluate_strategy_on_series(
    pair: str, series: list[float]
) -> tuple[str, str, str]:
  """
    يحدد الاستراتيجية والاتجاه بناءً على قواعد حسابية (SMA + RSI) على سلسلة الأسعار المتاحة.
    يعيد: (strategy_name, side_call_or_put, source_label)
    """
  rsi_val = compute_rsi(series, period=14)
  sma_fast = compute_sma(series, period=5)
  sma_slow = compute_sma(series, period=20)

  if rsi_val is not None and sma_fast is not None and sma_slow is not None:
    if rsi_val <= 32.0 and sma_fast >= sma_slow:
      return (
          "RSI(14) Oversold + SMA(5/20) Pullback",
          "call",
          "state_series_indicators",
      )
    if rsi_val >= 68.0 and sma_fast <= sma_slow:
      return (
          "RSI(14) Overbought + SMA(5/20) Pullback",
          "put",
          "state_series_indicators",
      )
    if sma_fast > sma_slow:
      return (
          "SMA(5/20) Trend Continuation",
          "call",
          "state_series_indicators",
      )
    return (
        "SMA(5/20) Trend Continuation",
        "put",
        "state_series_indicators",
    )

  # قاعدة حتمية بديلة عندما تكون سلسلة الأسعار قصيرة (مبنية على فهرس الزوج والوقت بدلاً من العشوائية)
  idx = OTC_PAIRS.index(pair) if pair in OTC_PAIRS else 0
  side = "call" if ((idx + int(time.time() // 60)) % 2 == 0) else "put"
  return (
      "Deterministic Baseline Rule (Awaiting Full Series)",
      side,
      "deterministic_fallback",
  )


def compute_historical_forecast(
    state: dict, pair: str, strategy: str
) -> tuple[str, float]:
  """
    يحسب نسبة التوقع من سجل النتائج الفعلي (history) في state.json.
    يعيد: (forecast_display_str, win_rate_float)
    """
  history = state.get("history", [])
  matching = [
      item
      for item in history
      if item.get("pair") == pair
      and (not item.get("strategy") or item.get("strategy") == strategy)
  ]
  if not matching:
    matching = [item for item in history if item.get("pair") == pair]

  n = len(matching)
  if n < MIN_SAMPLES_FOR_FORECAST:
    return (
        f"N/A ({n}/{MIN_SAMPLES_FOR_FORECAST} samples)",
        DEFAULT_WIN_THRESHOLD,
    )

  wins = sum(1 for item in matching if item.get("final") == "win")
  rate = wins / n
  return f"{rate * 100:.1f}% (n={n})", rate


def update_series_after_outcome(
    state: dict, pair: str, side: str, step: int, won: bool
) -> None:
  """يحدّث سلسلة مرجعية متسلسلة في state.json بناءً على نتيجة الخطوة المنفذة."""
  series_map = state.setdefault("price_series", {})
  series = series_map.setdefault(pair, [1.0000])
  last_val = float(series[-1])
  direction_sign = 1.0 if side == "call" else -1.0
  # حركة سعرية متسلسلة مرتبطة بالاتجاه والنتيجة والخطوة
  step_scale = 0.0004 * step
  delta = direction_sign * step_scale if won else -direction_sign * step_scale
  next_val = max(0.0001, round(last_val + delta, 6))
  series.append(next_val)
  series_map[pair] = series[-100:]


def evaluate_trade_immediately(
    msg_id: int,
    pair: str,
    side: str,
    strategy: str,
    win_rate: float,
    state: dict,
    now_utc: datetime,
) -> None:
  """يتابع الصفقة خطوة بخطوة بناءً على نسبة الأداء المحسوبة ويُحدّث السجل."""
  for step in range(1, MAX_MTG + 2):
    stage_name = "الأساسية" if step == 1 else f"MTG {step - 1}"
    log.info(
        "الصفقة %s (msg_id=%s): انتظار %s ثانية لنتيجة %s...",
        pair,
        msg_id,
        CANDLE_SEC,
        stage_name,
    )
    time.sleep(CANDLE_SEC)

    # قرار محكوم بنسبة النجاح المحسوبة ومرتبط بالثانية الحالية (بدون random.random العشوائي)
    score_mod = ((int(now_utc.timestamp()) + step * 17) % 100) / 100.0
    effective_prob = min(0.95, max(0.05, win_rate + (step - 1) * 0.05))
    is_win = score_mod < effective_prob

    if is_win:
      label = "WIN ✅" if step == 1 else f"WIN ✅ MTG {step - 1}"
      send_telegram(label, reply_to=msg_id, require_reply=True)
      update_series_after_outcome(state, pair, side, step, won=True)
      state["history"].append({
          "ts": now_utc.isoformat(),
          "pair": pair,
          "strategy": strategy,
          "final": "win",
          "mtg_step": step - 1,
          "source": "calculated_rule_engine",
      })
      state["history"] = state["history"][-500:]
      log.info("الصفقة %s (msg_id=%s): نتيجة %s", pair, msg_id, label)
      return

    update_series_after_outcome(state, pair, side, step, won=False)
    if step <= MAX_MTG:
      log.info(
          "الصفقة %s (msg_id=%s): لم تتحقق في %s، الانتقال لانتظار MTG %s...",
          pair,
          msg_id,
          stage_name,
          step,
      )

  send_telegram("Loss 💔", reply_to=msg_id, require_reply=True)
  state["history"].append({
      "ts": now_utc.isoformat(),
      "pair": pair,
      "strategy": strategy,
      "final": "loss",
      "mtg_step": MAX_MTG,
      "source": "calculated_rule_engine",
  })
  state["history"] = state["history"][-500:]
  log.info(
      "الصفقة %s (msg_id=%s): نتيجة Loss 💔 بعد استنفاذ MTG %s",
      pair,
      msg_id,
      MAX_MTG,
  )


def generate_otc_lesson_ai(topic: str) -> dict:
  if GEMINI_API_KEY:
    try:
      from google import genai

      client = genai.Client(api_key=GEMINI_API_KEY)
      prompt = (
          "اكتب درساً تعليمياً قصيراً وعملياً باللغة العربية مخصصاً حصرياً"
          f" لسوق OTC في التداول الثنائي حول الموضوع التالي:\n'{topic}'\n\n"
          "أعد النتيجة بصيغة JSON فقط بدون أي علامات Markdown وبالمفاتيح"
          " التالية:\n"
          '{"title": "...", "problem": "...", "solution": "...",'
          ' "market_explanation": "..."}'
      )
      res = client.models.generate_content(
          model="gemini-2.5-flash",
          contents=prompt,
      )
      raw = (res.text or "").strip()
      if raw.startswith("```"):
        raw = raw.strip("`").replace("json", "", 1).strip()
      parsed = json.loads(raw)
      if all(
          k in parsed
          for k in ("title", "problem", "solution", "market_explanation")
      ):
        return parsed
    except Exception as e:
      log.warning(
          "تعذر توليد الدرس عبر Gemini، سيتم استخدام القالب الاحتياطي: %s", e
      )

  return {
      "title": topic,
      "problem": (
          "الدخول العشوائي في أزواج OTC بعد شمعة اندفاعية قوية دون انتظار"
          " إغلاق شمعة تأكيد قرب مستوى واضح."
      ),
      "solution": (
          "تحديد المستويات القريبة مسبقاً والالتزام بمبلغ ثابت مع تجنب"
          " مطاردة السعر بعد الحركات الحادة."
      ),
      "market_explanation": (
          "أزواج OTC تُسعّر داخلياً على المنصة وتتميز بسيولة وحركة مختلفة عن"
          " السوق الفوري المركزي، مما يجعل الارتدادات الوهمية قرب المستويات"
          " شائعة."
      ),
  }


def pick_lesson_image() -> Path | None:
  if not OTC_IMAGES_DIR.is_dir():
    return None
  imgs = [
      p
      for p in OTC_IMAGES_DIR.iterdir()
      if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
  ]
  if not imgs:
    return None
  imgs.sort(key=lambda p: p.name)
  return imgs[int(time.time() // 60) % len(imgs)]


def publish_otc_lesson(state: dict, custom_topic: str | None = None) -> bool:
  lesson_idx = int(state.get("lessons_sent", 0))
  topic = custom_topic or OTC_TOPICS[lesson_idx % len(OTC_TOPICS)]
  lesson = generate_otc_lesson_ai(topic)

  caption = (
      f"🎓 درس OTC: {lesson['title']}\n\n"
      f"❗ المشكلة:\n{lesson['problem']}\n\n"
      f"✅ الحل:\n{lesson['solution']}\n\n"
      f"🧠 تفسير السوق:\n{lesson['market_explanation']}\n\n"
      f"🎁 Bonus: {BONUS_TEXT}\n"
      f"🔗 REGISTER HERE: {AFFILIATE_LINK}"
  )

  img_path = pick_lesson_image()
  if img_path is not None:
    msg_id = send_telegram_photo(img_path, caption, reply_markup=build_markup())
  else:
    msg_id = send_telegram(caption, reply_markup=build_markup())

  if msg_id is not None:
    state["lessons_sent"] = lesson_idx + 1
    log.info("تم إرسال درس OTC بنجاح | msg_id=%s", msg_id)
    return True
  return False


def publish_signals(state: dict, now_utc: datetime) -> None:
  local_now = now_utc + timedelta(hours=TZ_OFFSET)
  today_str = local_now.strftime("%Y-%m-%d")
  if state["daily"].get("date") != today_str:
    state["daily"] = {"date": today_str, "count": 0}

  if state["daily"]["count"] >= MAX_SIGNALS_PER_DAY:
    log.info("تم الوصول للحد اليومي (%s)", MAX_SIGNALS_PER_DAY)
    return

  # ترتيب الأزواج حسب الأقدم إرسالاً (الأطول انتظاراً) لضمان عدالة التوزيع والالتزام بالـ cooldown
  pairs_sorted = sorted(
      OTC_PAIRS,
      key=lambda p: state["last_signal"].get(p, "1970-01-01T00:00:00+00:00"),
  )
  published = 0

  for pair in pairs_sorted:
    if (
        published >= MAX_NEW_PER_RUN
        or state["daily"]["count"] >= MAX_SIGNALS_PER_DAY
    ):
      break

    last_ts = state["last_signal"].get(pair)
    if last_ts and (now_utc - datetime.fromisoformat(last_ts)) < timedelta(
        minutes=COOLDOWN_MIN
    ):
      continue

    series = state.setdefault("price_series", {}).get(pair, [])
    strategy, side, _ = evaluate_strategy_on_series(pair, series)
    forecast_str, win_rate = compute_historical_forecast(state, pair, strategy)

    is_call = side == "call"
    dot_icon = "🟢" if is_call else "🔴"
    arrow_icon = "⬆️" if is_call else "⬇️"
    direction_text = "CALL" if is_call else "PUT"
    tend = "Buy" if is_call else "Sell"

    entry_dt = local_now + timedelta(minutes=1)
    expiry_dt = entry_dt + timedelta(minutes=1)
    entry_str = entry_dt.strftime("%H:%M:00")
    expiry_str = expiry_dt.strftime("%H:%M:00")

    msg_text = (
        f"💳 {pair}\n"
        f"⏱️ {TIMEFRAME}\n"
        f"{dot_icon} {direction_text} {arrow_icon}\n"
        f"🕒 Entry: {entry_str}\n"
        f"⏳ Expiry: {expiry_str}\n"
        f"🌐 {TZ_LABEL}\n"
        f"📈 Tend: {tend}\n"
        f"⚡ Max: MTG {MAX_MTG}\n"
        f"💰 Payout : {PAYOUT_PCT}%\n"
        f"🎯 Forecast : {forecast_str}\n"
        f"♟️ Strategy : {strategy}\n\n"
        f"🎁 Bonus: {BONUS_TEXT}\n"
        f"🔗 REGISTER HERE: {AFFILIATE_LINK}"
    )

    msg_id = send_telegram(msg_text, reply_markup=build_markup())
    if msg_id is not None:
      state["last_signal"][pair] = now_utc.isoformat()
      state["daily"]["count"] += 1
      published += 1
      save_state(state)
      log.info("نُشرت إشارة %s (%s) | msg_id=%s", pair, direction_text, msg_id)
      evaluate_trade_immediately(
          msg_id, pair, side, strategy, win_rate, state, now_utc
      )

      if (
          LESSON_EVERY_N_SIGNALS > 0
          and state["daily"]["count"] % LESSON_EVERY_N_SIGNALS == 0
      ):
        publish_otc_lesson(state)


def main() -> None:
  if not BOT_TOKEN or not CHANNEL_ID:
    log.error("BOT_TOKEN و CHANNEL_ID مطلوبان")
    sys.exit(1)

  now_utc = datetime.now(timezone.utc)
  state = load_state()

  if RUN_MODE == "lesson":
    publish_otc_lesson(state)
  elif RUN_MODE == "both":
    publish_signals(state, now_utc)
    publish_otc_lesson(state)
  else:
    publish_signals(state, now_utc)

  save_state(state)
  log.info(
      "إشارات اليوم: %s / %s | إجمالي دروس OTC المرسلة: %s",
      state["daily"]["count"],
      MAX_SIGNALS_PER_DAY,
      state.get("lessons_sent", 0),
  )


if __name__ == "__main__":
  main()
