"""
اختبار استراتيجيات المستويات: الدعم والمقاومة، السيولة، الارتداد، الاختراق، وإعادة الاختبار.

المستويات (بلا نظر للمستقبل): أعلى سعر وأدنى سعر خلال آخر N شمعة قبل الشمعة الحالية.
  N=48 (4 ساعات) | 144 (12 ساعة) | 288 (يوم). هذه المستويات هي التي يتجمّع عندها وقف الخسارة (السيولة).
الاستراتيجيات:
  L1 ارتداد من دعم/مقاومة : الشمعة تلمس المستوى وتغلق بعيداً عنه (رفض سعري) → اتجاه الارتداد
  L2 سحب السيولة (Sweep)  : السعر يخترق المستوى بالظل ثم يغلق داخل المدى → عكس الاختراق
  L3 اختراق بزخم          : إغلاق خارج المستوى بجسم قوي → مع الاختراق
  L4 اختراق ثم إعادة اختبار: اختراق خلال آخر 12 شمعة ثم عودة للمستوى وإغلاق فوقه/تحته → مع الاختراق
  + نسخ مدمجة مع RSI لرفع الجودة.
نفس شروط القبول: n>=300، حد 99% > التعادل، وآخر ثلث >=100 إشارة وأعلى من التعادل.
ثم محاكاة «صفقة واحدة + تعويض واحد» (الإعداد الحالي) للقواعد الخمس الحالية وحدها ومعها كل مقبول.
ملف مستقل: لا يعتمد على backtest_seq.
"""
import warnings

import numpy as np
import pandas as pd

from backtest import BREAK_EVEN, MIN_N, MIN_TEST_N, PAIRS, Z99, load, rsi, wilson_low

warnings.filterwarnings("ignore")
CANDLE = pd.Timedelta(minutes=5)
MAX_STEPS = 2          # الصفقة + تعويض واحد (الإعداد الحالي)
COOLDOWN_MIN = 15
MAX_PER_PAIR_DAY = 15
NS = (48, 144, 288)
BASE = ["A1", "A2", "A3", "B2", "C4"]


def bbz(c, n=20):
    sd = c.rolling(n).std()
    return (c - c.rolling(n).mean()) / sd.where(sd != 0)


def sides(call, put):
    return call.astype(int) - put.astype(int)


def base_rules(c):
    r14, r7, z = rsi(c, 14), rsi(c, 7), bbz(c)
    return {
        "A1": sides((r14 < 25) & (z < -2.5), (r14 > 75) & (z > 2.5)),
        "A2": sides((r14 < 20) & (z < -2.0), (r14 > 80) & (z > 2.0)),
        "A3": sides((r14 < 30) & (z < -2.5), (r14 > 70) & (z > 2.5)),
        "B2": sides((r14 < 35) & (z < -2.5), (r14 > 65) & (z > 2.5)),
        "C4": sides((r7 < 10) & (z < -2.0), (r7 > 90) & (z > 2.0)),
    }, r14, z


def level_signals(df, r14):
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    tol = 0.15 * atr
    rng = (h - l).where(h != l)
    body = (c - o).abs() / rng
    bull, bear = c > o, c < o
    S = {}
    for n in NS:
        R = h.shift(1).rolling(n, min_periods=n).max()
        Sp = l.shift(1).rolling(n, min_periods=n).min()
        lab = {48: "4س", 144: "12س", 288: "يوم"}[n]
        # L1 ارتداد: لمس المستوى ثم إغلاق بعيد عنه
        touch_s = (l <= Sp + tol) & (c > Sp + tol) & bull
        touch_r = (h >= R - tol) & (c < R - tol) & bear
        S[f"L1 ارتداد من دعم/مقاومة ({lab})"] = sides(touch_s, touch_r)
        S[f"L1+RSI ارتداد ({lab})"] = sides(touch_s & (r14 < 40), touch_r & (r14 > 60))
        # L2 سحب السيولة: اختراق بالظل وإغلاق داخل المدى
        sweep_dn = (l < Sp) & (c > Sp)
        sweep_up = (h > R) & (c < R)
        S[f"L2 سحب سيولة ({lab})"] = sides(sweep_dn, sweep_up)
        S[f"L2+RSI سحب سيولة ({lab})"] = sides(sweep_dn & (r14 < 40), sweep_up & (r14 > 60))
        # L3 اختراق بزخم
        S[f"L3 اختراق بزخم ({lab})"] = sides((c > R) & (body > 0.6) & bull, (c < Sp) & (body > 0.6) & bear)
        # L3 معكوس (هل الاختراق كاذب غالباً؟)
        S[f"L3 عكس الاختراق ({lab})"] = sides((c < Sp) & (body > 0.6) & bear, (c > R) & (body > 0.6) & bull)
        # L4 اختراق ثم إعادة اختبار
        call4 = pd.Series(False, index=c.index)
        put4 = pd.Series(False, index=c.index)
        for j in range(2, 13):
            Rj, Sj = R.shift(j), Sp.shift(j)
            brk_up = (c.shift(j) > Rj) & (c.shift(j + 1) <= R.shift(j + 1))
            brk_dn = (c.shift(j) < Sj) & (c.shift(j + 1) >= Sp.shift(j + 1))
            call4 |= brk_up & (l <= Rj + tol) & (c > Rj) & bull
            put4 |= brk_dn & (h >= Sj - tol) & (c < Sj) & bear
        S[f"L4 اختراق + إعادة اختبار ({lab})"] = sides(call4, put4)
    return S


def evaluate(data):
    names = list(next(iter(data.values()))["S"].keys())
    rows = []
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
        ok_ = n >= MIN_N and low > BREAK_EVEN and tn >= MIN_TEST_N and tr > BREAK_EVEN
        rows.append((name, n, n / days, rate, low, tn, tr, "✅ مقبولة" if ok_ else "—"))
    return pd.DataFrame(rows, columns=["name", "n", "per_day", "rate", "low99", "test_n", "test_rate", "verdict"])


def simulate(data, chosen, order):
    ev = []
    for p, d in data.items():
        c = d["close"]
        sig = pd.Series(0, index=c.index)
        for nm in order:
            if nm in chosen:
                sig = sig.where(sig != 0, d["S"][nm])
        for i in np.flatnonzero(sig.values != 0):
            ev.append((c.index[i] + CANDLE, p, int(sig.values[i]), i))
    ev.sort(key=lambda e: e[0])
    busy, last, perday, taken = None, {}, {}, None
    trades = fw = fn = lw = ln = 0
    for ct, p, side, i in ev:
        if busy is not None and ct < busy:
            continue
        if taken == ct or (p in last and ct - last[p] < pd.Timedelta(minutes=COOLDOWN_MIN)):
            continue
        if perday.get((p, ct.normalize()), 0) >= MAX_PER_PAIR_DAY:
            continue
        c = data[p]["close"]; idx = c.index
        used, out = 0, None
        for k in range(MAX_STEPS):
            j = i + k
            if j + 1 >= len(c) or idx[j + 1] - idx[j] != CANDLE:
                out = "gap"; break
            used += 1
            d = c.iloc[j + 1] - c.iloc[j]
            if d == 0:
                out = "draw"; break
            win = d * side > 0
            if k == 0:
                fn += 1; fw += int(win)
            if win:
                out = "win"; break
            out = "loss"
        trades += 1; taken = ct; last[p] = ct
        perday[(p, ct.normalize())] = perday.get((p, ct.normalize()), 0) + 1
        busy = ct + CANDLE * max(1, used)
        if out == "win": lw += 1; ln += 1
        elif out == "loss": ln += 1
    alld = set()
    for d in data.values():
        alld |= set(d["close"].index.normalize())
    nd = max(1, len({x for x in alld if x.weekday() < 5}))
    return dict(per_day=trades / nd, first=fw / fn * 100 if fn else 0, fn=fn, fw=fw, chain=ln - lw, fin=ln, nd=nd)


def run(loader=load, pairs=PAIRS) -> None:
    data = {}
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 900:
            continue
        c = df["Close"]
        S, r14, z = base_rules(c)
        L = level_signals(df, r14)
        cover = sum((S[n] != 0).astype(int) for n in BASE) > 0
        S.update(L)
        for n, s in L.items():
            S[n + " ‹جديدة فقط›"] = s.where(~cover, 0)
        data[p] = {"S": S, "close": c}
    if not data:
        print("لا توجد بيانات"); return
    print(f"الأزواج: {len(data)} | نقطة التعادل: {BREAK_EVEN:.1f}%")
    ev = evaluate(data)
    print("\n=== استراتيجيات المستويات بمفردها (الصفقة الأولى فقط) ===")
    print(f"{'الاستراتيجية':<40}{'إشارات':>8}{'/يوم':>7}{'النسبة':>8}{'حد99':>7}{'اختبار':>8}{'نسبته':>7}  الحكم")
    full_rate = {r.name: r.rate for r in ev.itertuples()}
    for r in ev[~ev["name"].isin(BASE)].itertuples():
        if "جديدة فقط" in r.name and full_rate.get(r.name.replace(" ‹جديدة فقط›", ""), 0) <= BREAK_EVEN:
            continue   # لا نعرض «الجديدة فقط» إلا للصيغ التي تفوق نسبتها نقطة التعادل
        print(f"{r.name:<40}{r.n:>8}{r.per_day:>7.1f}{r.rate:>7.1f}%{r.low99:>6.1f}%{r.test_n:>8}{r.test_rate:>6.1f}%  {r.verdict}")
    passed = [n for n in ev[ev["verdict"] == "✅ مقبولة"]["name"] if n not in BASE and "جديدة فقط" not in n and n.startswith("L")]
    order = BASE + list(ev.sort_values("low99", ascending=False)["name"])
    st, prev = [], 0.0
    for _ in range(MAX_STEPS):
        x = (1 + prev) / 0.85; st.append(x); prev += x
    LU = sum(st)
    print(f"\n=== محاكاة صفقة واحدة + تعويض ({MAX_STEPS - 1}) | خسارة السلسلة = {LU:.2f} وحدة مقابل ربح وحدة ===")
    print(f"{'السيناريو':<34}{'صفقة/يوم':>9}{'أولى':>7}{'سلاسل خاسرة':>14}{'نسبتها':>8}{'/يوم':>6}{'ربح/صفقة':>10}")
    scen = {"القواعد الخمس الحالية": BASE}
    for n in passed:
        scen["+ " + n[:30]] = BASE + [n]
    if len(passed) > 1:
        scen["+ كل مقبولات المستويات"] = BASE + passed
    for nm, ch in scen.items():
        r = simulate(data, ch, order)
        q = r["chain"] / r["fin"] if r["fin"] else 0
        e = (1 - q) - q * LU
        print(f"{nm:<34}{r['per_day']:>9.1f}{r['first']:>6.1f}%{r['chain']:>8} من {r['fin']:<5}{q * 100:>7.1f}%{r['chain'] / r['nd']:>6.2f}{e:>10.2f}")
    print("\nالمقبولة:", ", ".join(passed) if passed else "لا شيء — لم تتجاوز شروط القبول فلن نضيفها.")
    print("ملاحظة: اختبرنا عدداً كبيراً من الصيغ، فقد تنجح واحدة صدفة؛ لذلك الشروط صارمة وننتظر تأكيداً على بيانات جديدة قبل الاعتماد.")


if __name__ == "__main__":
    run()
