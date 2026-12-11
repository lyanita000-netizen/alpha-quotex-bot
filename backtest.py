"""
اختبار استراتيجيات إضافية + محاكاة «صفقة واحدة في كل مرة» (مع التعويض الصامت حتى 3 مرات).
 
الهدف: زيادة عدد الصفقات اليومية **دون** خفض نسبة الفوز، بإضافة استراتيجيات ثبتت أفضليتها فقط.
 
شروط قبول أي استراتيجية (صارمة لأننا نجرّب عدداً كبيراً منها، وقد تنجح واحدة صدفة):
  - عدد الإشارات >= 300
  - الحد الأدنى لفاصل الثقة 99% (Wilson) أعلى من نقطة التعادل
  - آخر ثلث من الزمن (فترة اختبار) فيه >= 100 إشارة ونسبته أعلى من نقطة التعادل
الدخول عند إغلاق شمعة الإشارة، والخروج عند إغلاق الشمعة التالية (يُستبعد التعادل). لا نظر للمستقبل.
 
ثم نحاكي البوت: صفقة واحدة مفتوحة، نختار الأقوى |z|، تبريد 15 دقيقة لكل زوج، حد 15 صفقة للزوج يومياً.
"""
import warnings
 
import numpy as np
import pandas as pd
 
from backtest import BREAK_EVEN, MIN_N, MIN_TEST_N, PAIRS, Z99, load, m15_rsi, rsi, wilson_low
 
warnings.filterwarnings("ignore")
MAX_STEPS = 4            # الصفقة + 3 تعويضات
COOLDOWN_MIN = 15
MAX_PER_PAIR_DAY = 15
CANDLE = pd.Timedelta(minutes=5)
 
 
# ---------- مؤشرات ----------
def bbz(c, n=20):
    sd = c.rolling(n).std()
    return (c - c.rolling(n).mean()) / sd.where(sd != 0)
 
 
def stoch(df, k=14, d=3):
    ll, hh = df["Low"].rolling(k).min(), df["High"].rolling(k).max()
    return (100 * (df["Close"] - ll) / (hh - ll).where(hh != ll)).rolling(d).mean()
 
 
def cci(df, n=20):
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    sma = tp.rolling(n).mean()
    md = tp.rolling(n).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma) / (0.015 * md.where(md != 0))
 
 
def willr(df, n=14):
    hh, ll = df["High"].rolling(n).max(), df["Low"].rolling(n).min()
    return -100 * (hh - df["Close"]) / (hh - ll).where(hh != ll)
 
 
def sides(call, put):
    return call.astype(int) - put.astype(int)
 
 
def build(df: pd.DataFrame) -> dict:
    c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
    r14, r7, z = rsi(c, 14), rsi(c, 7), bbz(c)
    K, C, W = stoch(df), cci(df), willr(df)
    rng = (h - l).where(h != l)
    lower_w = (pd.concat([o, c], axis=1).min(axis=1) - l) / rng
    upper_w = (h - pd.concat([o, c], axis=1).max(axis=1)) / rng
    e50, e200 = c.ewm(span=50, adjust=False).mean(), c.ewm(span=200, adjust=False).mean()
    r15 = m15_rsi(c)
    red = (c < o)
    green = (c > o)
    S = {}
    # --- الحالية ---
    S["A1 RSI25/75+BB2.5"] = sides((r14 < 25) & (z < -2.5), (r14 > 75) & (z > 2.5))
    S["A2 RSI20/80+BB2.0"] = sides((r14 < 20) & (z < -2.0), (r14 > 80) & (z > 2.0))
    S["A3 RSI30/70+BB2.5"] = sides((r14 < 30) & (z < -2.5), (r14 > 70) & (z > 2.5))
    # --- تنويعات ---
    S["B1 RSI30/70+BB2.0"] = sides((r14 < 30) & (z < -2.0), (r14 > 70) & (z > 2.0))
    S["B2 RSI35/65+BB2.5"] = sides((r14 < 35) & (z < -2.5), (r14 > 65) & (z > 2.5))
    S["B3 RSI30/70+BB3.0"] = sides((r14 < 30) & (z < -3.0), (r14 > 70) & (z > 3.0))
    # --- مؤشرات أخرى ---
    S["C1 Stoch10/90+BB2.0"] = sides((K < 10) & (z < -2.0), (K > 90) & (z > 2.0))
    S["C2 CCI±200+BB2.0"] = sides((C < -200) & (z < -2.0), (C > 200) & (z > 2.0))
    S["C3 Williams-95/-5+BB2.0"] = sides((W < -95) & (z < -2.0), (W > -5) & (z > 2.0))
    S["C4 RSI7 10/90+BB2.0"] = sides((r7 < 10) & (z < -2.0), (r7 > 90) & (z > 2.0))
    S["C5 RSI30/70+BB2+ذيل"] = sides((r14 < 30) & (z < -2.0) & (lower_w >= 0.4), (r14 > 70) & (z > 2.0) & (upper_w >= 0.4))
    S["C6 ارتداد مع الاتجاه"] = sides((e50 > e200) & (r14 < 30) & (z < -1.5), (e50 < e200) & (r14 > 70) & (z > 1.5))
    S["C7 3 شموع+RSI30/70"] = sides(red & red.shift(1) & red.shift(2) & (r14 < 30) & (z < -1.8),
                                    green & green.shift(1) & green.shift(2) & (r14 > 70) & (z > 1.8))
    S["C8 RSI14+RSI M15"] = sides((r14 < 25) & (r15 < 35), (r14 > 75) & (r15 > 65))
    return {"S": S, "z": z}
 
 
# ---------- تقييم كل استراتيجية ----------
def evaluate(data: dict) -> pd.DataFrame:
    rows, names = [], list(next(iter(data.values()))["S"].keys())
    for name in names:
        recs = []
        for p, d in data.items():
            c = d["close"]
            diff = c.shift(-1) - c
            step = c.index.to_series().shift(-1) - c.index.to_series()
            side = d["S"][name]
            ok = (side != 0) & (step == CANDLE) & diff.notna() & (diff != 0)
            recs.append(pd.DataFrame({"t": c.index[ok], "win": ((diff * side) > 0)[ok].values}))
        r = pd.concat(recs).sort_values("t")
        n = len(r)
        if n == 0:
            rows.append((name, 0, 0, 0, 0, 0, 0, "لا إشارات")); continue
        w = int(r["win"].sum())
        rate, low = w / n * 100, wilson_low(w, n, Z99)
        cut = r["t"].iloc[0] + (r["t"].iloc[-1] - r["t"].iloc[0]) * 2 / 3
        te = r[r["t"] > cut]
        tn, tr = len(te), (te["win"].mean() * 100 if len(te) else 0)
        days = max(1, r["t"].dt.normalize().nunique())
        ok = n >= MIN_N and low > BREAK_EVEN and tn >= MIN_TEST_N and tr > BREAK_EVEN
        rows.append((name, n, n / days, rate, low, tn, tr, "✅ مقبولة" if ok else "—"))
    return pd.DataFrame(rows, columns=["name", "n", "per_day", "rate", "low99", "test_n", "test_rate", "verdict"])
 
 
# ---------- محاكاة «صفقة واحدة» ----------
def simulate(data: dict, chosen: list, order: list) -> dict:
    ev = []
    for p, d in data.items():
        c, z = d["close"], d["z"]
        sig = pd.Series(0, index=c.index)
        for nm in order:                      # الأولوية للأعلى ترتيباً
            if nm in chosen:
                s = d["S"][nm]
                sig = sig.where(sig != 0, s)
        idx = np.flatnonzero(sig.values != 0)
        for i in idx:
            ev.append((c.index[i] + CANDLE, p, int(sig.values[i]), abs(float(z.iloc[i])) if pd.notna(z.iloc[i]) else 0.0, i))
    ev.sort(key=lambda e: (e[0], -e[3]))
    busy_until, last_sig, per_pair = None, {}, {}
    trades, first_w, first_n, fin_w, fin_n, chain_loss, draws = 0, 0, 0, 0, 0, 0, 0
    day_set = set()
    for d in data.values():
        day_set |= set(d["close"].index.normalize())
    day_set = {x for x in day_set if x.weekday() < 5}
    taken_at = None
    for ct, p, side, strength, i in ev:
        if busy_until is not None and ct < busy_until:
            continue
        if taken_at == ct:
            continue
        if p in last_sig and ct - last_sig[p] < pd.Timedelta(minutes=COOLDOWN_MIN):
            continue
        if per_pair.get((p, ct.normalize()), 0) >= MAX_PER_PAIR_DAY:
            continue
        c = data[p]["close"]
        idxs = c.index
        outcome, used = None, 0
        for k in range(MAX_STEPS):
            j = i + k
            if j + 1 >= len(c) or idxs[j + 1] - idxs[j] != CANDLE:
                outcome = "gap"; break
            used += 1
            dd = c.iloc[j + 1] - c.iloc[j]
            if dd == 0:
                outcome = "draw"; break
            win = (dd * side) > 0
            if k == 0:
                first_n += 1; first_w += int(win)
            if win:
                outcome = "win"; break
            outcome = "loss"
        trades += 1
        taken_at = ct
        last_sig[p] = ct
        per_pair[(p, ct.normalize())] = per_pair.get((p, ct.normalize()), 0) + 1
        busy_until = ct + CANDLE * max(1, used)
        if outcome == "win":
            fin_w += 1; fin_n += 1
        elif outcome == "loss":
            fin_n += 1; chain_loss += 1
        elif outcome == "draw":
            draws += 1
    days = max(1, len(day_set))
    return dict(trades=trades, per_day=trades / days, first=(first_w / first_n * 100 if first_n else 0), first_n=first_n,
                overall=(fin_w / fin_n * 100 if fin_n else 0), chain_loss=chain_loss, draws=draws, days=days)
 
 
def run(loader=load, pairs=PAIRS) -> None:
    data = {}
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 600:
            continue
        b = build(df); b["close"] = df["Close"]
        data[p] = b
    if not data:
        print("لا توجد بيانات"); return
    days = max(d["close"].index.normalize().nunique() for d in data.values())
    print(f"الأزواج: {len(data)} | الأيام: ~{days} | نقطة التعادل: {BREAK_EVEN:.1f}%")
    print("\n=== كل استراتيجية بمفردها (الصفقة الأولى فقط) ===")
    print(f"{'الاستراتيجية':<26}{'إشارات':>8}{'/يوم':>6}{'النسبة':>8}{'حد99':>7}{'اختبار':>8}{'نسبته':>7}  الحكم")
    ev = evaluate(data)
    for r in ev.itertuples():
        print(f"{r.name:<26}{r.n:>8}{r.per_day:>6.1f}{r.rate:>7.1f}%{r.low99:>6.1f}%{r.test_n:>8}{r.test_rate:>6.1f}%  {r.verdict}")
    order = list(ev.sort_values("low99", ascending=False)["name"])
    current = ["A1 RSI25/75+BB2.5", "A2 RSI20/80+BB2.0", "A3 RSI30/70+BB2.5"]
    passed = list(ev[ev["verdict"] == "✅ مقبولة"]["name"])
    scen = {
        "الحالي (3 قواعد)": current,
        "الحالي + المقبولة": sorted(set(current) | set(passed)),
        "المقبولة فقط": passed,
        "كل الاستراتيجيات (للمقارنة)": list(ev["name"]),
    }
    print("\n=== محاكاة صفقة واحدة في كل مرة (تعويض صامت حتى 3) ===")
    print(f"{'السيناريو':<30}{'صفقات/يوم':>10}{'أولى':>8}{'إجمالية':>9}{'سلاسل خاسرة':>14}")
    for nm, ch in scen.items():
        if not ch:
            print(f"{nm:<30}  (لا توجد استراتيجيات)"); continue
        s = simulate(data, ch, order)
        print(f"{nm:<30}{s['per_day']:>10.1f}{s['first']:>7.1f}%{s['overall']:>8.1f}%{s['chain_loss']:>10} من {s['trades']}")
    print("\nالمقبولة:", ", ".join(passed) if passed else "لا شيء")
    print("ملاحظة: النتائج على الماضي ولا تضمن المستقبل. لا نضيف للبوت إلا ما نجح هنا.")
 
 
if __name__ == "__main__":
    run()
 
