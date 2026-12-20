"""
هل يمكن انتقاء «الإشارات الأقوى فقط» (صفقتان إلى 5 في اليوم) ورفع نسبة الفوز فعلاً؟

درجة الإشارة (بلا نظر للمستقبل) من:
  K  = كم قاعدة من القواعد الخمس (A1,A2,A3,B2,C4) تعطي الاتجاه نفسه في الشمعة نفسها (تلاقي)
  |z| = مدى ابتعاد السعر عن متوسط بولنجر
  RSI7 = شدة التشبّع (قرب 0 أو 100)
نختبر مرشّحات (عتبات) مختلفة، وكل واحد منها نقيس: إشارات/يوم، نسبة الفوز، حدّ الثقة 99%،
نسبة آخر ثلث من المدة، وفي كم أسبوع تجاوز نقطة التعادل. نقبل فقط ما يحقق n>=150 مع حد 99% > التعادل.
ثم محاكاة «صفقة واحدة + تعويض واحد» للمرشحات المقبولة.
ملف مستقل (يعتمد على backtest.py فقط).
"""
import warnings

import numpy as np
import pandas as pd

from backtest import BREAK_EVEN, PAIRS, Z99, load, rsi, wilson_low
import backtest_levels as bl

warnings.filterwarnings("ignore")
CANDLE = pd.Timedelta(minutes=5)
MIN_N = 150


def features(df):
    c = df["Close"]
    S, r14, z = bl.base_rules(c)
    r7 = rsi(c, 7)
    K = sum((S[n] != 0).astype(int) for n in bl.BASE)
    side = pd.Series(0, index=c.index)
    for n in bl.BASE:
        side = side.where(side != 0, S[n])
    az = z.abs()
    ext7 = pd.concat([100 - r7, r7], axis=1).min(axis=1)   # 0 = تشبّع أقصى
    return {"close": c, "side": side, "K": K, "z": az, "ext7": ext7}


FILTERS = {
    "كل القواعد الخمس (الحالي)": lambda d: d["K"] >= 1,
    "تلاقي قاعدتين+": lambda d: d["K"] >= 2,
    "تلاقي 3 قواعد+": lambda d: d["K"] >= 3,
    "تلاقي 4 قواعد+": lambda d: d["K"] >= 4,
    "|z| ≥ 3.0": lambda d: d["z"] >= 3.0,
    "|z| ≥ 3.5": lambda d: d["z"] >= 3.5,
    "RSI7 ≤ 5 أو ≥ 95": lambda d: d["ext7"] <= 5,
    "تلاقي 2+ و |z| ≥ 3.0": lambda d: (d["K"] >= 2) & (d["z"] >= 3.0),
    "تلاقي 3+ و |z| ≥ 3.0": lambda d: (d["K"] >= 3) & (d["z"] >= 3.0),
    "|z| ≥ 3.0 و RSI7 ≤ 5": lambda d: (d["z"] >= 3.0) & (d["ext7"] <= 5),
}


def evaluate(data):
    rows, evs = [], {}
    for name, f in FILTERS.items():
        recs = []
        for p, d in data.items():
            c = d["close"]
            m = f(d) & (d["side"] != 0)
            diff = c.shift(-1) - c
            step = c.index.to_series().shift(-1) - c.index.to_series()
            ok = m & (step == CANDLE) & diff.notna() & (diff != 0)
            recs.append(pd.DataFrame({"t": c.index[ok], "win": ((diff * d["side"]) > 0)[ok].values, "p": p}))
        r = pd.concat(recs).sort_values("t")
        evs[name] = r
        n = len(r)
        if n == 0:
            rows.append((name, 0, 0, 0, 0, 0, "0/0", "لا إشارات")); continue
        w = int(r["win"].sum())
        days = max(1, r["t"].dt.normalize().nunique())
        cut = r["t"].iloc[0] + (r["t"].iloc[-1] - r["t"].iloc[0]) * 2 / 3
        te = r[r["t"] > cut]
        wk = r.groupby(r["t"].dt.strftime("%G-%V"))["win"].agg(["mean", "count"])
        wk = wk[wk["count"] >= 15]
        wkok = f"{int((wk['mean'] * 100 > BREAK_EVEN).sum())}/{len(wk)}"
        low = wilson_low(w, n, Z99)
        ok_ = n >= MIN_N and low > BREAK_EVEN and len(te) >= 50 and te["win"].mean() * 100 > BREAK_EVEN
        rows.append((name, n, n / days, w / n * 100, low, (te["win"].mean() * 100 if len(te) else 0), wkok, "✅ مقبول" if ok_ else "—"))
    return rows


def simulate(data, name, max_steps=2):
    f = FILTERS[name]
    ev = []
    for p, d in data.items():
        m = (f(d) & (d["side"] != 0)).values
        for i in np.flatnonzero(m):
            ev.append((d["close"].index[i] + CANDLE, p, int(d["side"].values[i]), float(d["z"].iloc[i]), i))
    ev.sort(key=lambda e: (e[0], -e[3]))
    busy, last, taken = None, {}, None
    trades = fw = fn = lw = ln = 0
    for ct, p, side, st, i in ev:
        if busy is not None and ct < busy:
            continue
        if taken == ct or (p in last and ct - last[p] < pd.Timedelta(minutes=15)):
            continue
        c = data[p]["close"]; idx = c.index
        used, out = 0, None
        for k in range(max_steps):
            j = i + k
            if j + 1 >= len(c) or idx[j + 1] - idx[j] != CANDLE:
                out = "gap"; break
            used += 1
            d_ = c.iloc[j + 1] - c.iloc[j]
            if d_ == 0:
                out = "draw"; break
            win = d_ * side > 0
            if k == 0:
                fn += 1; fw += int(win)
            if win:
                out = "win"; break
            out = "loss"
        trades += 1; taken = ct; last[p] = ct
        busy = ct + CANDLE * max(1, used)
        if out == "win": lw += 1; ln += 1
        elif out == "loss": ln += 1
    alld = set()
    for d in data.values():
        alld |= set(d["close"].index.normalize())
    nd = max(1, len({x for x in alld if x.weekday() < 5}))
    return trades / nd, (fw / fn * 100 if fn else 0), ln - lw, ln, nd


def run(loader=load, pairs=PAIRS) -> None:
    data = {}
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 900:
            continue
        data[p] = features(df)
    if not data:
        print("لا توجد بيانات"); return
    print(f"الأزواج: {len(data)} | نقطة التعادل: {BREAK_EVEN:.1f}%")
    rows = evaluate(data)
    print(f"\n{'المرشّح':<30}{'إشارات':>8}{'/يوم':>7}{'النسبة':>8}{'حد99':>7}{'آخر ثلث':>9}{'أسابيع>تعادل':>13}  الحكم")
    for r in rows:
        print(f"{r[0]:<30}{r[1]:>8}{r[2]:>7.1f}{r[3]:>7.1f}%{r[4]:>6.1f}%{r[5]:>8.1f}%{r[6]:>13}  {r[7]}")
    LU = 1 / 0.85 + (1 + 1 / 0.85) / 0.85 if False else None
    s1 = 1 / 0.85; s2 = (1 + s1) / 0.85; LU = s1 + s2
    print(f"\n=== محاكاة صفقة واحدة + تعويض واحد (خسارة السلسلة {LU:.2f} وحدة) للمرشحات المقبولة ===")
    print(f"{'المرشّح':<30}{'صفقة/يوم':>9}{'أولى':>7}{'سلاسل خاسرة':>14}{'/يوم':>7}{'ربح/صفقة':>10}")
    shown = 0
    for r in rows:
        if r[7] != "✅ مقبول":
            continue
        pd_, first, ch, fin, nd = simulate(data, r[0])
        q = ch / fin if fin else 0
        print(f"{r[0]:<30}{pd_:>9.1f}{first:>6.1f}%{ch:>8} من {fin:<5}{ch / nd:>7.2f}{(1 - q) - q * LU:>10.2f}")
        shown += 1
    if not shown:
        print("لا مرشّح مقبول: الانتقاء لم يرفع النسبة بثبات، فلا داعي له.")
    print("\nكيف تقرأ: كلما قلّ العدد في اليوم تصغر العينة وتقل موثوقية النسبة؛ لا نعتمد إلا المقبول ✅ وبثبات الأسابيع.")


if __name__ == "__main__":
    run()
