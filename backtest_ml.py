"""
اختبار صارم لنموذج تعلّم آلي على 27 زوجاً حقيقياً (شموع M5، آخر ~58 يوماً).

المنهج (لتفادي الوهم):
  - Walk-forward: يُدرَّب النموذج على الماضي فقط ثم يُختبر على أسبوع لم يره، ثم يتقدم.
  - الأعمدة كلها محسوبة من شموع مغلقة فقط (بلا نظر للمستقبل).
  - الهدف: هل إغلاق الشمعة التالية أعلى من الحالية؟ (يُستبعد التعادل)
  - لا نقبل النموذج إلا إذا: العينة >= 300، والحد الأدنى لفاصل ثقة 99% > نقطة التعادل (54.1%).
  - نقارن دائماً بخط الأساس: قاعدتنا RSI+بولنجر الحالية.
"""
import math
import warnings

import numpy as np
import pandas as pd

from backtest import BREAK_EVEN, PAIRS, Z99, load, rsi, wilson_low

warnings.filterwarnings("ignore")
THRESHOLDS = [0.52, 0.54, 0.56, 0.58, 0.60]
TEST_DAYS = 7
MIN_TRAIN_DAYS = 21


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
    f = pd.DataFrame(index=df.index)
    m20 = c.rolling(20).mean(); sd20 = c.rolling(20).std()
    f["rsi14"] = rsi(c, 14); f["rsi7"] = rsi(c, 7)
    f["z20"] = (c - m20) / sd20.where(sd20 != 0)
    ret = c.pct_change()
    vol = ret.rolling(20).std().replace(0, np.nan)
    for k in (1, 2, 3, 5, 10):
        f[f"ret{k}"] = c.pct_change(k) / vol            # حركة معيّرة بالتقلب
    f["vol"] = vol / vol.rolling(100).mean()
    rng = (h - l).replace(0, np.nan)
    f["body"] = (c - o) / rng
    f["upper"] = (h - pd.concat([o, c], axis=1).max(axis=1)) / rng
    f["lower"] = (pd.concat([o, c], axis=1).min(axis=1) - l) / rng
    for n in (20, 50):
        f[f"ema{n}"] = (c - c.ewm(span=n, adjust=False).mean()) / (vol * c)
    f["hour_sin"] = np.sin(2 * np.pi * df.index.hour / 24)
    f["hour_cos"] = np.cos(2 * np.pi * df.index.hour / 24)
    diff = c.shift(-1) - c
    ok = (df.index.to_series().shift(-1) - df.index.to_series() == pd.Timedelta(minutes=5)) & (diff != 0) & diff.notna()
    f["y"] = (diff > 0).astype(float).where(ok)
    f["base_call"] = ((f["rsi14"] < 25) & (f["z20"] < -2.5))
    f["base_put"] = ((f["rsi14"] > 75) & (f["z20"] > 2.5))
    return f


def report(name, wins, n):
    if n == 0:
        return f"{name:<34}{0:>7}"
    rate = wins / n * 100
    low99 = wilson_low(wins, n, Z99)
    ok = n >= 300 and low99 > BREAK_EVEN
    tag = "✅ نجح" if ok else ("عينة صغيرة" if n < 300 else "بلا أفضلية مؤكدة")
    return f"{name:<34}{n:>7}{rate:>7.1f}%{low99:>7.1f}%   {tag}"


def run(loader=load, pairs=PAIRS, make_model=None) -> None:
    from sklearn.ensemble import HistGradientBoostingClassifier
    if make_model is None:
        make_model = lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150, l2_regularization=1.0)

    frames = []
    for p in pairs:
        try:
            df = loader(p)
        except Exception as exc:
            print(f"! {p}: {exc}"); df = None
        if df is None or len(df) < 600:
            continue
        f = make_features(df); f["pair"] = p
        frames.append(f)
    if not frames:
        print("لا توجد بيانات"); return
    data = pd.concat(frames).sort_index()
    feat_cols = [c for c in data.columns if c not in ("y", "pair", "base_call", "base_put")]
    data = data.dropna(subset=feat_cols)
    start, end = data.index.min(), data.index.max()
    days = (end - start).days
    print(f"الأزواج: {data['pair'].nunique()} | الأيام: {days} | صفوف: {len(data)} | نقطة التعادل: {BREAK_EVEN:.1f}%")

    preds = []
    t0 = start + pd.Timedelta(days=MIN_TRAIN_DAYS)
    while t0 < end:
        t1 = t0 + pd.Timedelta(days=TEST_DAYS)
        train = data[(data.index < t0)].dropna(subset=["y"])
        test = data[(data.index >= t0) & (data.index < t1)].dropna(subset=["y"])
        if len(train) > 5000 and len(test) > 100:
            model = make_model()
            model.fit(train[feat_cols], train["y"])
            p_up = model.predict_proba(test[feat_cols])[:, 1]
            out = test[["y", "base_call", "base_put"]].copy(); out["p_up"] = p_up
            preds.append(out)
        t0 = t1
    if not preds:
        print("بيانات غير كافية للـ walk-forward"); return
    res = pd.concat(preds)
    print(f"عدد صفوف الاختبار خارج العينة: {len(res)}")
    print(f"{'الاستراتيجية':<34}{'إشارات':>7}{'نسبة':>8}{'حد99':>8}   الحكم")

    # خط الأساس: قاعدتنا الحالية على نفس فترة الاختبار
    b_call = res[res["base_call"]]; b_put = res[res["base_put"]]
    wins = int(b_call["y"].sum() + (1 - b_put["y"]).sum()); n = len(b_call) + len(b_put)
    print(report("خط الأساس RSI+بولنجر (A)", wins, n))
    # كل الصفوف (اتجاه عشوائي تقريباً)
    print(report("شراء دائماً (مرجع)", int(res["y"].sum()), len(res)))

    for th in THRESHOLDS:
        call = res[res["p_up"] >= th]; put = res[res["p_up"] <= 1 - th]
        wins = int(call["y"].sum() + (1 - put["y"]).sum()); n = len(call) + len(put)
        print(report(f"النموذج ثقة >= {th:.2f}", wins, n))
    print("\nملاحظة: ما لم يظهر '✅ نجح' مع عينة كبيرة فلا نعتمد النموذج في القناة.")


if __name__ == "__main__":
    run()
