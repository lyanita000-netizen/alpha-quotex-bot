"""
اختبار استراتيجيات Price Profile (توزيع الأسعار حسب الزمن) فوق القواعد الحالية.

لماذا Price Profile وليس Volume Profile؟ بيانات الفوركس المجانية لا تحتوي حجماً حقيقياً،
فنستعمل الزمن الذي قضاه السعر عند كل مستوى (TPO) خلال آخر N شمعة (لا نظر للمستقبل: النافذة تنتهي قبل شمعة الإشارة).
  POC  = المستوى الأكثر زمناً (مركز التوازن)
  VAL/VAH = حدّا منطقة القيمة (نقرّبها بالمئينين 15 و85 من الأسعار في النافذة)
الفكرة: السعر الذي يبتعد كثيراً خارج منطقة القيمة مع تشبّع RSI يميل للعودة إليها.

نفس شروط القبول الصارمة (n>=300، حد 99% > نقطة التعادل، وآخر ثلث >= 100 إشارة وأعلى من التعادل).
ثم نعرض: القيمة المضافة (الإشارات التي لا تغطيها القواعد الخمس الحالية) + محاكاة صفقة واحدة مع التعويض.
نتائج الاستراتيجيات الفاشلة تُعرض كاملة.
"""
import numpy as np
import pandas as pd

import backtest_seq as bs
from backtest import BREAK_EVEN, PAIRS, Z99, load, rsi, wilson_low

BASE = ["A1 RSI25/75+BB2.5", "A2 RSI20/80+BB2.0", "A3 RSI30/70+BB2.5", "B2 RSI35/65+BB2.5", "C4 RSI7 10/90+BB2.0"]
BINS = 40


def poc_series(c: pd.Series, w: int) -> pd.Series:
    v = c.values
    out = np.full(len(v), np.nan)
    for i in range(w, len(v)):
        win = v[i - w:i]
        lo, hi = win.min(), win.max()
        if hi <= lo:
            continue
        h, edges = np.histogram(win, bins=BINS, range=(lo, hi))
        k = int(h.argmax())
        out[i] = (edges[k] + edges[k + 1]) / 2
    return pd.Series(out, index=c.index)


def profile_signals(c: pd.Series, r14: pd.Series, z: pd.Series) -> dict:
    S = {}
    sd = {}
    q = {}
    for w in (144, 288, 576):
        past = c.shift(1)
        q[w] = {p: past.rolling(w, min_periods=w).quantile(p) for p in (0.05, 0.10, 0.15, 0.85, 0.90, 0.95)}
        sd[w] = past.rolling(w, min_periods=w).std()
    def sides(call, put):
        return call.astype(int) - put.astype(int)
    S["P1 خارج القيمة 15/85 +RSI30/70 (يوم)"] = sides((c < q[288][0.15]) & (r14 < 30), (c > q[288][0.85]) & (r14 > 70))
    S["P2 خارج القيمة 10/90 +RSI25/75 (يوم)"] = sides((c < q[288][0.10]) & (r14 < 25), (c > q[288][0.90]) & (r14 > 75))
    S["P3 بعد عن POC 1.5σ +RSI30/70 (يوم)"] = None   # يُحسب أدناه
    S["P4 حد القيمة 5/95 +BB2.0 (يوم)"] = sides((c < q[288][0.05]) & (z < -2.0), (c > q[288][0.95]) & (z > 2.0))
    S["P5 خارج القيمة 15/85 +RSI30/70 (يومان)"] = sides((c < q[576][0.15]) & (r14 < 30), (c > q[576][0.85]) & (r14 > 70))
    S["P6 خارج القيمة 10/90 +RSI30/70 (12 ساعة)"] = sides((c < q[144][0.10]) & (r14 < 30), (c > q[144][0.90]) & (r14 > 70))
    poc = poc_series(c, 288)
    dist = (c - poc) / sd[288].where(sd[288] != 0)
    S["P3 بعد عن POC 1.5σ +RSI30/70 (يوم)"] = sides((dist < -1.5) & (r14 < 30), (dist > 1.5) & (r14 > 70))
    return S


def run(loader=load, pairs=PAIRS) -> None:
    data = {}
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 900:
            continue
        b = bs.build(df); b["close"] = df["Close"]
        c = df["Close"]
        r14, z = rsi(c, 14), bs.bbz(c)
        P = profile_signals(c, r14, z)
        cover = sum((b["S"][n] != 0).astype(int) for n in BASE) > 0
        for n, s in P.items():
            b["S"][n] = s
            b["S"][n.split(" ")[0] + " (جديدة فقط)"] = s.where(~cover, 0)
        data[p] = b
    if not data:
        print("لا توجد بيانات"); return
    print(f"الأزواج: {len(data)} | نقطة التعادل: {BREAK_EVEN:.1f}%")
    ev = bs.evaluate(data)
    print("\n=== Price Profile بمفردها (الصفقة الأولى فقط) ===")
    print(f"{'الاستراتيجية':<44}{'إشارات':>8}{'/يوم':>6}{'النسبة':>8}{'حد99':>7}{'اختبار':>8}{'نسبته':>7}  الحكم")
    for r in ev[ev["name"].str.startswith("P")].itertuples():
        print(f"{r.name:<44}{r.n:>8}{r.per_day:>6.1f}{r.rate:>7.1f}%{r.low99:>6.1f}%{r.test_n:>8}{r.test_rate:>6.1f}%  {r.verdict}")
    print("\n(الصفوف «جديدة فقط» = الإشارات التي لا تغطيها القواعد الخمس الحالية: هذه ما يضيفه Price Profile فعلاً)")
    order = list(ev.sort_values("low99", ascending=False)["name"])
    passed = [n for n in ev[ev["verdict"] == "✅ مقبولة"]["name"] if n.startswith("P") and "جديدة" not in n]
    scen = {"الحالي + B2 + C4 (5 قواعد)": BASE}
    for n in passed:
        scen["+ " + n.split(" ")[0]] = BASE + [n]
    if len(passed) > 1:
        scen["+ كل مقبولات Profile"] = BASE + passed
    st, prev = [], 0.0
    for _ in range(bs.MAX_STEPS):
        x = (1 + prev) / 0.85; st.append(x); prev += x
    loss_units = sum(st)
    print("\n=== محاكاة صفقة واحدة في كل مرة (تعويض صامت حتى 3) ===")
    print(f"{'السيناريو':<30}{'صفقة/يوم':>9}{'أولى':>7}{'سلاسل خاسرة':>13}{'نسبتها':>8}{'حد أعلى99':>10}{'خاسرة/يوم':>10}{'ربح/صفقة':>10}")
    for nm, ch in scen.items():
        s_ = bs.simulate(data, ch, order)
        n_, k_ = s_["fin_n"], s_["chain_loss"]
        qq = k_ / n_ * 100 if n_ else 0
        q_up = (1 - wilson_low(n_ - k_, n_, Z99) / 100) * 100 if n_ else 0
        e = (1 - qq / 100) - qq / 100 * loss_units
        print(f"{nm:<30}{s_['per_day']:>9.1f}{s_['first']:>6.1f}%{k_:>6} من {n_:<5}{qq:>7.2f}%{q_up:>9.2f}%{k_ / s_['days']:>10.2f}{e:>10.2f}")
    print("\nالمقبولة:", ", ".join(passed) if passed else "لا شيء — Price Profile لم يتجاوز شروط القبول، ولن نضيفه.")
    print("ملاحظة: النتائج على الماضي ولا تضمن المستقبل.")


if __name__ == "__main__":
    run()
