"""
مكتبة قواعد التحليل الفني الكلاسيكية (من كتب التداول) على شمعة 5 دقائق — اختبار صارم واحد.

نختبر ~50 قاعدة بتعريفها الكتبي (اتجاه الإشارة كما تُدرَّس، لا نقلبها بعد رؤية النتيجة):
  زخم/اتجاه : MACD، تقاطع المتوسطات EMA، ارتداد على EMA، ADX، Parabolic SAR، Ichimoku، Heikin-Ashi، Donchian
  تذبذب     : Stochastic، CCI، Williams %R، RSI (عودة من التشبّع، 50، الدايفرجنس)
  نطاقات    : Bollinger (إعادة الدخول، الانضغاط)، Keltner، البعد عن المتوسط
  شموع      : Engulfing، Hammer/Shooting Star، Morning/Evening Star، Three Soldiers/Crows، Piercing/Dark Cloud،
              Harami، Inside Bar، Marubozu، شموع متتالية، شمعة كبيرة
  مستويات   : Pivot يومي (S1/R1)، Fibonacci 61.8%

كيف نتجنّب الخداع (اختبار 50 قاعدة يُنتج «نجاحاً» بالصدفة):
  1) نقسم الزمن: أول 60% للاختيار، وآخر 40% للتأكيد (لم تُستعمل في الاختيار).
  2) تصحيح تعدّد الاختبارات: حد الثقة في فترة الاختيار 3.5σ (Bonferroni تقريباً لـ50 اختباراً) فوق نقطة التعادل.
  3) ثم نشترط أن تتجاوز التعادل في فترة التأكيد مع حد ثقة 95% > 50%.
القاعدة المقبولة ✅ تجتاز الشرطين معاً. ونعرض كل القواعد بنتائجها (الفاشلة أيضاً).
"""
import warnings

import numpy as np
import pandas as pd

from backtest import BREAK_EVEN, PAIRS, load, rsi, wilson_low

warnings.filterwarnings("ignore")
CANDLE = pd.Timedelta(minutes=5)
Z_BONF = 3.5
Z95 = 1.645
SPLIT = 0.6


def sides(call, put):
    return call.fillna(False).astype(int) - put.fillna(False).astype(int)


def cross_up(a, b):
    return (a > b) & (a.shift(1) <= b.shift(1))


def cross_dn(a, b):
    return (a < b) & (a.shift(1) >= b.shift(1))


def ema(x, n):
    return x.ewm(span=n, adjust=False).mean()


def atr_(h, l, c, n=14):
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean(), tr


def sar(h, l, af0=0.02, afmax=0.2):
    n = len(h); hv, lv = h.values, l.values
    out = np.zeros(n); trend = np.ones(n)
    up = True; ep = hv[0]; s = lv[0]; af = af0
    for i in range(1, n):
        s = s + af * (ep - s)
        if up:
            s = min(s, lv[i - 1], lv[i - 2] if i > 1 else lv[i - 1])
            if lv[i] < s:
                up = False; s = ep; ep = lv[i]; af = af0
            elif hv[i] > ep:
                ep = hv[i]; af = min(af + af0, afmax)
        else:
            s = max(s, hv[i - 1], hv[i - 2] if i > 1 else hv[i - 1])
            if hv[i] > s:
                up = True; s = ep; ep = hv[i]; af = af0
            elif lv[i] < ep:
                ep = lv[i]; af = min(af + af0, afmax)
        out[i] = s; trend[i] = 1 if up else -1
    return pd.Series(trend, index=h.index)


def rules(df):
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    R = {}
    atr, tr = atr_(h, l, c)
    r14 = rsi(c, 14)
    body = (c - o).abs(); rng = (h - l).where(h != l)
    upper = h - pd.concat([o, c], axis=1).max(axis=1)
    lower = pd.concat([o, c], axis=1).min(axis=1) - l
    bull, bear = c > o, c < o
    # --- MACD
    macd = ema(c, 12) - ema(c, 26); sig = ema(macd, 9); hist = macd - sig
    R["MACD: عبور الهيستوغرام للصفر"] = sides(cross_up(hist, hist * 0), cross_dn(hist, hist * 0))
    R["MACD: تقاطع الإشارة من تحت/فوق الصفر"] = sides(cross_up(macd, sig) & (macd < 0), cross_dn(macd, sig) & (macd > 0))
    # --- EMA
    for a, b in ((9, 21), (5, 13), (20, 50)):
        R[f"EMA {a}/{b}: تقاطع"] = sides(cross_up(ema(c, a), ema(c, b)), cross_dn(ema(c, a), ema(c, b)))
    e20, e50 = ema(c, 20), ema(c, 50)
    R["ارتداد على EMA20 مع اتجاه EMA50"] = sides((e20 > e50) & (l <= e20) & (c > e20) & bull, (e20 < e50) & (h >= e20) & (c < e20) & bear)
    # --- Stochastic
    for k_, d_, nm in ((14, 3, "14,3,3"), (5, 3, "5,3,3")):
        ll, hh = l.rolling(k_).min(), h.rolling(k_).max()
        K = 100 * (c - ll) / (hh - ll).where(hh != ll); K = K.rolling(d_).mean(); D = K.rolling(3).mean()
        R[f"Stochastic {nm}: تقاطع في التشبّع"] = sides(cross_up(K, D) & (K < 20), cross_dn(K, D) & (K > 80))
    # --- CCI
    tp = (h + l + c) / 3
    cci = (tp - tp.rolling(20).mean()) / (0.015 * tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True))
    R["CCI: عودة فوق -100 / تحت +100"] = sides(cross_up(cci, cci * 0 - 100), cross_dn(cci, cci * 0 + 100))
    R["CCI: عودة فوق -200 / تحت +200"] = sides(cross_up(cci, cci * 0 - 200), cross_dn(cci, cci * 0 + 200))
    # --- Williams %R
    wr = -100 * (h.rolling(14).max() - c) / (h.rolling(14).max() - l.rolling(14).min()).where(h.rolling(14).max() != l.rolling(14).min())
    R["Williams %R: عبور -80 / -20"] = sides(cross_up(wr, wr * 0 - 80), cross_dn(wr, wr * 0 - 20))
    # --- RSI
    R["RSI: عودة فوق 30 / تحت 70"] = sides(cross_up(r14, r14 * 0 + 30), cross_dn(r14, r14 * 0 + 70))
    R["RSI: عبور 50"] = sides(cross_up(r14, r14 * 0 + 50), cross_dn(r14, r14 * 0 + 50))
    lowc, highc = c.rolling(10).min().shift(1), c.rolling(10).max().shift(1)
    lowr, highr = r14.rolling(10).min().shift(1), r14.rolling(10).max().shift(1)
    R["RSI: دايفرجنس بسيط"] = sides((c < lowc) & (r14 > lowr + 5) & (r14 < 45), (c > highc) & (r14 < highr - 5) & (r14 > 55))
    # --- Bollinger / Keltner / SMA distance
    m20, s20 = c.rolling(20).mean(), c.rolling(20).std()
    up_b, lo_b = m20 + 2 * s20, m20 - 2 * s20
    R["Bollinger: إعادة الدخول من خارج النطاق"] = sides((c.shift(1) < lo_b.shift(1)) & (c >= lo_b), (c.shift(1) > up_b.shift(1)) & (c <= up_b))
    bw = (up_b - lo_b) / m20
    sq = bw <= bw.rolling(100).quantile(0.2)
    R["Bollinger: اختراق بعد الانضغاط"] = sides(sq.shift(1) & (c > up_b), sq.shift(1) & (c < lo_b))
    kup, klo = e20 + 2 * atr, e20 - 2 * atr
    R["Keltner: إغلاق خارج القناة (ارتداد)"] = sides(c < klo, c > kup)
    dist = (c - m20) / atr
    R["البعد عن SMA20 > 2.5 ATR (ارتداد)"] = sides(dist < -2.5, dist > 2.5)
    # --- ADX / SAR / Ichimoku / HA / Donchian
    upm, dnm = h.diff(), -l.diff()
    pdm = ((upm > dnm) & (upm > 0)) * upm; mdm = ((dnm > upm) & (dnm > 0)) * dnm
    atr14 = tr.ewm(alpha=1 / 14, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / atr14; mdi = 100 * mdm.ewm(alpha=1 / 14, adjust=False).mean() / atr14
    adx = (100 * (pdi - mdi).abs() / (pdi + mdi).where((pdi + mdi) != 0)).ewm(alpha=1 / 14, adjust=False).mean()
    R["ADX>25: تقاطع DI"] = sides(cross_up(pdi, mdi) & (adx > 25), cross_dn(pdi, mdi) & (adx > 25))
    st = sar(h, l)
    R["Parabolic SAR: انقلاب"] = sides((st == 1) & (st.shift(1) == -1), (st == -1) & (st.shift(1) == 1))
    tenkan = (h.rolling(9).max() + l.rolling(9).min()) / 2; kijun = (h.rolling(26).max() + l.rolling(26).min()) / 2
    R["Ichimoku: تقاطع Tenkan/Kijun"] = sides(cross_up(tenkan, kijun), cross_dn(tenkan, kijun))
    hac = (o + h + l + c) / 4; hao = ((o.shift(1) + c.shift(1)) / 2).fillna(o)
    hab = hac > hao
    R["Heikin-Ashi: تغيّر اللون"] = sides(hab & ~hab.shift(1).fillna(False).astype(bool), ~hab & hab.shift(1).fillna(False).astype(bool))
    R["Donchian 20: اختراق"] = sides(c > h.rolling(20).max().shift(1), c < l.rolling(20).min().shift(1))
    # --- شموع
    R["شمعة كبيرة (>2 ATR): استمرار"] = sides((body > 2 * atr) & bull, (body > 2 * atr) & bear)
    R["شمعة كبيرة (>2 ATR): ارتداد"] = sides((body > 2 * atr) & bear, (body > 2 * atr) & bull)
    tr_dn, tr_up = c < c.rolling(10).mean(), c > c.rolling(10).mean()
    R["Hammer / Shooting Star"] = sides((lower >= 2 * body) & (upper <= 0.3 * body) & (body > 0) & tr_dn, (upper >= 2 * body) & (lower <= 0.3 * body) & (body > 0) & tr_up)
    R["Engulfing"] = sides(bear.shift(1) & bull & (c > o.shift(1)) & (o <= c.shift(1)), bull.shift(1) & bear & (c < o.shift(1)) & (o >= c.shift(1)))
    zz = (c - m20) / s20.where(s20 != 0)
    R["Engulfing عند طرف بولنجر"] = sides(bear.shift(1) & bull & (c > o.shift(1)) & (o <= c.shift(1)) & (zz.shift(1) < -1.5), bull.shift(1) & bear & (c < o.shift(1)) & (o >= c.shift(1)) & (zz.shift(1) > 1.5))
    sm = body.shift(1) < 0.3 * rng.shift(1)
    R["Morning / Evening Star"] = sides(bear.shift(2) & (body.shift(2) > 0.6 * rng.shift(2)) & sm & bull & (c > (o.shift(2) + c.shift(2)) / 2), bull.shift(2) & (body.shift(2) > 0.6 * rng.shift(2)) & sm & bear & (c < (o.shift(2) + c.shift(2)) / 2))
    sol = bull & bull.shift(1) & bull.shift(2) & (c > c.shift(1)) & (c.shift(1) > c.shift(2)) & (body > 0.5 * rng)
    cro = bear & bear.shift(1) & bear.shift(2) & (c < c.shift(1)) & (c.shift(1) < c.shift(2)) & (body > 0.5 * rng)
    R["Three Soldiers / Crows: استمرار"] = sides(sol, cro)
    R["Piercing / Dark Cloud"] = sides(bear.shift(1) & bull & (o < l.shift(1)) & (c > (o.shift(1) + c.shift(1)) / 2) & (c < o.shift(1)), bull.shift(1) & bear & (o > h.shift(1)) & (c < (o.shift(1) + c.shift(1)) / 2) & (c > o.shift(1)))
    inside = (pd.concat([o, c], axis=1).max(axis=1) < pd.concat([o.shift(1), c.shift(1)], axis=1).max(axis=1)) & (pd.concat([o, c], axis=1).min(axis=1) > pd.concat([o.shift(1), c.shift(1)], axis=1).min(axis=1))
    R["Harami"] = sides(inside & bear.shift(1) & bull, inside & bull.shift(1) & bear)
    ib = (h.shift(1) < h.shift(2)) & (l.shift(1) > l.shift(2))
    R["Inside Bar: كسر"] = sides(ib & (c > h.shift(2)), ib & (c < l.shift(2)))
    R["Marubozu: استمرار"] = sides((body > 0.9 * rng) & bull, (body > 0.9 * rng) & bear)
    for k in (3, 4):
        ub = sum(bull.shift(i).fillna(False).astype(int) for i in range(k)) == k
        db = sum(bear.shift(i).fillna(False).astype(int) for i in range(k)) == k
        R[f"{k} شموع متتالية: ارتداد"] = sides(db, ub)
        R[f"{k} شموع متتالية: استمرار"] = sides(ub, db)
    # --- Pivot يومي
    day = c.index.normalize()
    dh, dl, dc = h.groupby(day).max(), l.groupby(day).min(), c.groupby(day).last()
    P = (dh + dl + dc) / 3
    S1, R1 = (2 * P - dh).shift(1), (2 * P - dl).shift(1)
    S1, R1 = S1.reindex(day).set_axis(c.index), R1.reindex(day).set_axis(c.index)
    R["Pivot يومي: رفض S1 / R1"] = sides((l <= S1) & (c > S1), (h >= R1) & (c < R1))
    # --- Fibonacci 61.8
    hi, lo = h.rolling(48).max(), l.rolling(48).min()
    ihi = h.rolling(48).apply(np.argmax, raw=True); ilo = l.rolling(48).apply(np.argmin, raw=True)
    upsw, dnsw = ihi > ilo, ilo > ihi
    f_up, f_dn = hi - 0.618 * (hi - lo), lo + 0.618 * (hi - lo)
    R["Fibonacci 61.8%: ارتداد"] = sides(upsw & (l <= f_up) & (c > f_up) & bull, dnsw & (h >= f_dn) & (c < f_dn) & bear)
    return R


def collect(loader, pairs):
    data = {}
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 900:
            continue
        data[p] = {"R": rules(df), "close": df["Close"]}
    return data


def run(loader=load, pairs=PAIRS) -> None:
    data = collect(loader, pairs)
    if not data:
        print("لا توجد بيانات"); return
    t0 = min(d["close"].index.min() for d in data.values()); t1 = max(d["close"].index.max() for d in data.values())
    cut = t0 + (t1 - t0) * SPLIT
    names = list(next(iter(data.values()))["R"].keys())
    print(f"الأزواج: {len(data)} | القواعد: {len(names)} | التعادل {BREAK_EVEN:.1f}% | الاختيار: حتى {cut:%Y-%m-%d} | التأكيد: بعدها")
    rows = []
    for nm in names:
        recs = []
        for p, d in data.items():
            c = d["close"]; diff = c.shift(-1) - c
            step = c.index.to_series().shift(-1) - c.index.to_series()
            side = d["R"][nm]
            ok = (side != 0) & (step == CANDLE) & diff.notna() & (diff != 0)
            recs.append(pd.DataFrame({"t": c.index[ok], "win": ((diff * side) > 0)[ok].values}))
        r = pd.concat(recs)
        tr_, te_ = r[r["t"] <= cut], r[r["t"] > cut]
        def stat(x, z):
            n = len(x)
            return (n, x["win"].mean() * 100 if n else 0, wilson_low(int(x["win"].sum()), n, z) if n else 0)
        n1, r1, l1 = stat(tr_, Z_BONF); n2, r2, l2 = stat(te_, Z95)
        days = max(1, r["t"].dt.normalize().nunique())
        ok = n1 >= 300 and l1 > BREAK_EVEN and n2 >= 150 and r2 > BREAK_EVEN and l2 > 50
        rows.append((nm, n1 + n2, (n1 + n2) / days, n1, r1, l1, n2, r2, l2, ok))
    rows.sort(key=lambda x: x[7], reverse=True)
    print(f"\n{'القاعدة':<44}{'/يوم':>6}{'اختيار n':>9}{'نسبة':>7}{'حد3.5σ':>8}{'تأكيد n':>9}{'نسبة':>7}{'حد95':>7}  الحكم")
    for r in rows:
        print(f"{r[0]:<44}{r[2]:>6.1f}{r[3]:>9}{r[4]:>6.1f}%{r[5]:>7.1f}%{r[6]:>9}{r[7]:>6.1f}%{r[8]:>6.1f}%  {'✅ مقبولة' if r[9] else '—'}")
    acc = [r[0] for r in rows if r[9]]
    print("\nالمقبولة:", "، ".join(acc) if acc else "لا شيء — لا قاعدة كلاسيكية اجتازت الشرط الصارم على شمعة 5 دقائق.")
    best = max(rows, key=lambda x: x[7])
    print(f"أفضل نسبة تأكيد: {best[0]} = {best[7]:.1f}% (حد95 {best[8]:.1f}%).")
    print("ملاحظة: قواعد الكتب صُمّمت غالباً لأطر أكبر ولأوامر بوقف وهدف، لا لخيار ينتهي بعد 5 دقائق؛ لذلك ضعف أغلبها هنا متوقع.")


if __name__ == "__main__":
    run()
