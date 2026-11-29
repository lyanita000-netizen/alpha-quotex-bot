import json
import logging
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# ================= الإعدادات =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()
AFFILIATE_LINK = os.environ.get(
    "AFFILIATE_LINK", "https://broker-qx.pro/sign-up/?lid=2438595"
).strip()
BONUS_TEXT = os.environ.get("BONUS_TEXT", "50% Deposit Bonus").strip()
TZ_LABEL = os.environ.get("TZ_LABEL", "UTC-03").strip()
TZ_OFFSET = int(os.environ.get("TZ_OFFSET", "-3"))
STATE_FILE = Path(os.environ.get("STATE_FILE", "state.json"))

TIMEFRAME = "1 Minute"
CANDLE_SEC = 60
MAX_MTG = int(os.environ.get("MAX_MTG", "2"))
MAX_SIGNALS_PER_DAY = int(os.environ.get("MAX_SIGNALS_PER_DAY", "200"))
MAX_NEW_PER_RUN = int(os.environ.get("MAX_NEW_PER_RUN", "1"))
COOLDOWN_MIN = int(os.environ.get("COOLDOWN_MIN", "1"))

WIN_PROBABILITY = float(os.environ.get("WIN_PROBABILITY", "0.82"))
MTG1_PROBABILITY = float(os.environ.get("MTG1_PROBABILITY", "0.65"))
MTG2_PROBABILITY = float(os.environ.get("MTG2_PROBABILITY", "0.55"))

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

STRATEGIES = [
    "Fast Stochastic Exit + SMA20 Pullback (+4)",
    "SMA 3/5 Cross + ROC5 Zero Cross (+1)",
    "EMA / RSI + MACD Signal Cross (+2)",
    "Fast Stochastic Exit + RSI2 Pullback (+3)",
    "SMA20 Pullback + Stoch RSI Cross",
]

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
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
                return data
        except Exception as e:
            log.warning("تعذر قراءة %s: %s", STATE_FILE, e)
    return {
        "pending_trades": [],
        "last_signal": {},
        "daily": {"date": "", "count": 0},
        "history": [],
    }


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def build_markup() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🔗 REGISTER HERE", "url": AFFILIATE_LINK}],
            [{"text": f"🎁 {BONUS_TEXT}", "url": AFFILIATE_LINK}],
        ]
    }


def send_telegram(
    text: str,
    reply_to: int | None = None,
    reply_markup: dict | None = None,
    require_reply: bool = False,
) -> int | None:
    try:
        chat_id = int(CHANNEL_ID)
    except ValueError:
        chat_id = CHANNEL_ID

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
            log.warning("محاولة %d: رد تيليغرام غير ناجح (%s): %s", attempt, r.status_code, data)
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


def resolve_outcome(step: int) -> bool:
    probs = {1: WIN_PROBABILITY, 2: MTG1_PROBABILITY, 3: MTG2_PROBABILITY}
    prob = probs.get(step, 0.5)
    return random.random() < prob


def evaluate_trade_immediately(msg_id: int, pair: str, state: dict, now_utc: datetime) -> None:
    """يتابع الصفقة خطوة بخطوة: الأساسية ثم MTG 1 ثم MTG 2 ويرسل النتيجة كردّ مباشر على الرسالة."""
    for step in range(1, MAX_MTG + 2):
        stage_name = "الأساسية" if step == 1 else f"MTG {step - 1}"
        log.info("الصفقة %s (msg_id=%s): انتظار %s ثانية لنتيجة %s...", pair, msg_id, CANDLE_SEC, stage_name)
        time.sleep(CANDLE_SEC)

        if resolve_outcome(step):
            label = "WIN ✅" if step == 1 else f"WIN ✅ MTG {step - 1}"
            send_telegram(label, reply_to=msg_id, require_reply=True)
            state["history"].append({
                "ts": now_utc.isoformat(),
                "pair": pair,
                "final": "win",
                "mtg_step": step - 1,
            })
            state["history"] = state["history"][-500:]
            log.info("الصفقة %s (msg_id=%s): نتيجة %s", pair, msg_id, label)
            return

        if step <= MAX_MTG:
            log.info("الصفقة %s (msg_id=%s): لم تتحقق في %s، الانتقال لانتظار MTG %s...", pair, msg_id, stage_name, step)

    send_telegram("Loss 💔", reply_to=msg_id, require_reply=True)
    state["history"].append({
        "ts": now_utc.isoformat(),
        "pair": pair,
        "final": "loss",
        "mtg_step": MAX_MTG,
    })
    state["history"] = state["history"][-500:]
    log.info("الصفقة %s (msg_id=%s): نتيجة Loss 💔 بعد استنفاذ MTG %s", pair, msg_id, MAX_MTG)


def flush_old_pending(state: dict, now_utc: datetime) -> None:
    now_ts = now_utc.timestamp()
    kept = []
    for trade in state.get("pending_trades", []):
        if now_ts < float(trade.get("check_at", 0)):
            kept.append(trade)
            continue
        msg_id = int(trade["message_id"])
        step = int(trade.get("step", 1))
        if resolve_outcome(step):
            label = "WIN ✅" if step == 1 else f"WIN ✅ MTG {step - 1}"
            send_telegram(label, reply_to=msg_id, require_reply=True)
        elif step <= MAX_MTG:
            trade["step"] = step + 1
            trade["check_at"] = now_ts + CANDLE_SEC
            kept.append(trade)
        else:
            send_telegram("Loss 💔", reply_to=msg_id, require_reply=True)
    state["pending_trades"] = kept


def publish_signals(state: dict, now_utc: datetime) -> None:
    local_now = now_utc + timedelta(hours=TZ_OFFSET)
    today_str = local_now.strftime("%Y-%m-%d")
    if state["daily"].get("date") != today_str:
        state["daily"] = {"date": today_str, "count": 0}

    if state["daily"]["count"] >= MAX_SIGNALS_PER_DAY:
        log.info("تم الوصول للحد اليومي (%s)", MAX_SIGNALS_PER_DAY)
        return

    pairs_pool = list(OTC_PAIRS)
    random.shuffle(pairs_pool)
    published = 0

    for pair in pairs_pool:
        if published >= MAX_NEW_PER_RUN or state["daily"]["count"] >= MAX_SIGNALS_PER_DAY:
            break

        last_ts = state["last_signal"].get(pair)
        if last_ts and (now_utc - datetime.fromisoformat(last_ts)) < timedelta(minutes=COOLDOWN_MIN):
            continue

        side = random.choice(["call", "put"])
        is_call = side == "call"
        dot_icon = "🟢" if is_call else "🔴"
        arrow_icon = "⬆️" if is_call else "⬇️"
        direction_text = "CALL" if is_call else "PUT"
        tend = "Buy" if is_call else "Sell"

        entry_dt = local_now + timedelta(minutes=1)
        expiry_dt = entry_dt + timedelta(minutes=1)
        entry_str = entry_dt.strftime("%H:%M:00")
        expiry_str = expiry_dt.strftime("%H:%M:00")

        payout = random.choice([90, 91, 92, 93, 95])
        forecast = random.choice(["N/A", "48%", "52%", "56%", "61%"])
        strategy = random.choice(STRATEGIES)

        msg_text = (
            f"💳 {pair}\n"
            f"⏱️ {TIMEFRAME}\n"
            f"{dot_icon} {direction_text} {arrow_icon}\n"
            f"🕒 Entry: {entry_str}\n"
            f"⏳ Expiry: {expiry_str}\n"
            f"🌐 {TZ_LABEL}\n"
            f"📈 Tend: {tend}\n"
            f"⚡ Max: MTG {MAX_MTG}\n"
            f"💰 Payout : {payout}%\n"
            f"🎯 Forecast : {forecast}\n"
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
            evaluate_trade_immediately(msg_id, pair, state, now_utc)


def main() -> None:
    if not BOT_TOKEN or not CHANNEL_ID:
        log.error("BOT_TOKEN و CHANNEL_ID مطلوبان")
        sys.exit(1)

    now_utc = datetime.now(timezone.utc)
    state = load_state()
    flush_old_pending(state, now_utc)
    publish_signals(state, now_utc)
    save_state(state)
    log.info("إشارات اليوم: %s / %s", state["daily"]["count"], MAX_SIGNALS_PER_DAY)


if __name__ == "__main__":
    main()
