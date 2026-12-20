"""رسوم توضيحية للدروس (أمثلة تعليمية مولّدة بالكود، وليست نتائج صفقات حقيقية)."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
 
plt.rcParams["font.family"] = "DejaVu Sans"
BG, FG, GRID = "#0f1724", "#e8edf5", "#1f2a3d"
UP, DN, ACC, MUTE = "#22c55e", "#ef4444", "#f5b301", "#8ea0ba"
 
 
def ar(s: str) -> str:
    return s   # matplotlib الحديث يشكّل العربية بنفسه
 
 
def _fig(title: str, sub: str = ""):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    for sp in ax.spines.values(): sp.set_color(GRID)
    ax.tick_params(colors=MUTE, labelsize=8)
    ax.grid(color=GRID, lw=0.6)
    fig.text(0.5, 0.95, ar(title), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    if sub:
        fig.text(0.5, 0.885, ar(sub), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    fig.subplots_adjust(top=0.82, bottom=0.16, left=0.08, right=0.97)
    return fig, ax
 
 
def candle(ax, x, o, h, l, c, w=0.6):
    col = UP if c >= o else DN
    ax.plot([x, x], [l, h], color=col, lw=1.4, zorder=2)
    ax.add_patch(Rectangle((x - w / 2, min(o, c)), w, max(abs(c - o), 1e-6), color=col, zorder=3))
 
 
def series(n=60, seed=3, drift=0.0, vol=1.0, start=100.0):
    rng = np.random.default_rng(seed)
    closes = [start]
    for _ in range(n):
        closes.append(closes[-1] + drift + rng.normal(0, vol))
    o = closes[:-1]; c = closes[1:]
    h = [max(a, b) + abs(rng.normal(0, vol * .5)) for a, b in zip(o, c)]
    l = [min(a, b) - abs(rng.normal(0, vol * .5)) for a, b in zip(o, c)]
    return np.array(o), np.array(h), np.array(l), np.array(c)
 
 
def draw_series(ax, o, h, l, c):
    for i in range(len(o)):
        candle(ax, i, o[i], h[i], l[i], c[i])
 
 
def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    g = np.clip(d, 0, None); L = np.clip(-d, 0, None)
    ag = np.zeros_like(c); al = np.zeros_like(c)
    ag[0] = g[0]; al[0] = L[0]
    for i in range(1, len(c)):
        ag[i] = (ag[i - 1] * (n - 1) + g[i]) / n
        al[i] = (al[i - 1] * (n - 1) + L[i]) / n
    rs = ag / np.where(al == 0, 1e-9, al)
    return 100 - 100 / (1 + rs)
 
 
def img_candle_anatomy(path):
    fig, ax = _fig("تشريح الشمعة اليابانية", "كل شمعة تلخّص أربعة أسعار")
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
    for x, o, c, name, col in [(2.5, 3, 7, "شمعة صاعدة", UP), (7.5, 7, 3, "شمعة هابطة", DN)]:
        ax.plot([x, x], [1.5, 8.5], color=col, lw=2)
        ax.add_patch(Rectangle((x - .6, min(o, c)), 1.2, abs(c - o), color=col))
        ax.text(x, 0.4, ar(name), color=col, ha="center", fontsize=12, weight="bold")
    for y, t, x in [(8.5, "الأعلى High", 3.6), (7, "الإغلاق Close", 3.6), (3, "الافتتاح Open", 3.6), (1.5, "الأدنى Low", 3.6)]:
        ax.annotate(ar(t), (2.5 + .1, y), (x + 1.2, y), color=FG, fontsize=10, va="center",
                    arrowprops=dict(arrowstyle="-", color=MUTE, ls="--"))
    for y, t in [(7, "Open"), (3, "Close"), (8.5, "High"), (1.5, "Low")]:
        pass
    ax.text(5, 5, ar("الجسم = الفرق بين الافتتاح والإغلاق\nالظل = أعلى وأدنى سعر وصله"), color=ACC, ha="center", va="center", fontsize=10)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_support_resistance(path):
    o, h, l, c = series(70, seed=11, vol=0.9)
    # حصر السعر بين مستويين
    c = 100 + 4 * np.sin(np.linspace(0, 6.2, 70)) + np.random.default_rng(5).normal(0, .5, 70)
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) + .6; l = np.minimum(o, c) - .6
    fig, ax = _fig("الدعم والمقاومة", "مستويات يرتدّ منها السعر مراراً")
    draw_series(ax, o, h, l, c)
    top, bot = h.max() - .3, l.min() + .3
    ax.axhline(top, color=DN, ls="--", lw=1.5); ax.axhline(bot, color=UP, ls="--", lw=1.5)
    ax.text(1, top + .5, ar("مقاومة: السعر يرتدّ للأسفل"), color=DN, fontsize=10)
    ax.text(1, bot - 1.2, ar("دعم: السعر يرتدّ للأعلى"), color=UP, fontsize=10)
    ax.set_xlim(-1, 71)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_breakeven(path):
    fig, ax = _fig("نقطة التعادل", "كم نسبة الفوز المطلوبة لكل عائد؟")
    pays = [70, 75, 80, 85, 90]
    be = [100 / (1 + p / 100) for p in pays]
    bars = ax.bar([f"{p}%" for p in pays], be, color=ACC, width=.55)
    for b, v in zip(bars, be):
        ax.text(b.get_x() + b.get_width() / 2, v + .6, f"{v:.1f}%", ha="center", color=FG, fontsize=11)
    ax.axhline(50, color=MUTE, ls=":", lw=1)
    ax.set_ylim(40, 62); ax.set_xlabel(ar("عائد الصفقة"), color=MUTE); ax.set_ylabel(ar("نسبة الفوز للتعادل"), color=MUTE)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_rsi(path):
    o, h, l, c = series(90, seed=21, vol=1.1)
    c = c + 6 * np.sin(np.linspace(0, 9, len(c)))
    o = np.concatenate([[c[0]], c[:-1]]); h = np.maximum(o, c) + .5; l = np.minimum(o, c) - .5
    r = rsi(c)
    fig = plt.figure(figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("مؤشر RSI"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("فوق 70 = ارتفاع كبير، تحت 30 = هبوط كبير"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    a1 = fig.add_axes([0.06, 0.38, 0.91, 0.42]); a2 = fig.add_axes([0.06, 0.1, 0.91, 0.24], sharex=a1)
    for a in (a1, a2):
        a.set_facecolor(BG); a.grid(color=GRID, lw=.6); a.tick_params(colors=MUTE, labelsize=8)
        for sp in a.spines.values(): sp.set_color(GRID)
    draw_series(a1, o, h, l, c)
    a2.plot(r, color=ACC, lw=1.4); a2.axhline(70, color=DN, ls="--", lw=1); a2.axhline(30, color=UP, ls="--", lw=1)
    a2.fill_between(range(len(r)), 70, r, where=r > 70, color=DN, alpha=.3)
    a2.fill_between(range(len(r)), 30, r, where=r < 30, color=UP, alpha=.3)
    a2.set_ylim(0, 100); a1.tick_params(labelbottom=False)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_bollinger(path):
    o, h, l, c = series(80, seed=8, vol=1.0)
    c = c + 3 * np.sin(np.linspace(0, 8, len(c)))
    o = np.concatenate([[c[0]], c[:-1]]); h = np.maximum(o, c) + .4; l = np.minimum(o, c) - .4
    import pandas as pd
    s = pd.Series(c); m = s.rolling(20).mean(); sd = s.rolling(20).std()
    fig, ax = _fig("بولنجر باند", "نطاق حول المتوسط: الخروج منه يعني بُعداً عن المعتاد")
    draw_series(ax, o, h, l, c)
    ax.plot(m, color=ACC, lw=1.3); ax.plot(m + 2 * sd, color=MUTE, lw=1); ax.plot(m - 2 * sd, color=MUTE, lw=1)
    ax.fill_between(range(len(c)), (m - 2 * sd).values, (m + 2 * sd).values, color=MUTE, alpha=.12)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_trend(path):
    o, h, l, c = series(60, seed=2, drift=0.35, vol=.9)
    fig, ax = _fig("الاتجاه الصاعد", "قمم وقيعان كل منها أعلى من السابق")
    draw_series(ax, o, h, l, c)
    x = np.arange(len(c)); k = np.polyfit(x, l, 1)
    ax.plot(x, np.polyval(k, x) - 1.2, color=UP, ls="--", lw=1.5)
    ax.text(2, c.max() - 1, ar("خط الاتجاه: دعم يصعد مع السعر"), color=UP, fontsize=10)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_money(path):
    fig, ax = _fig("إدارة رأس المال", "رصيد 100$ — كم تخاطر في الصفقة؟")
    lab = ["1%\n(1$)", "2%\n(2$)", "10%\n(10$)", "50%\n(50$)"]
    runs = [100, 50, 10, 1]
    vals = [100 / (1 + 0)]  # placeholder
    streak = [int(np.log(0.5) / np.log(1 - p)) if p < 1 else 1 for p in (.01, .02, .10, .50)]
    bars = ax.bar([ar("") + t for t in lab], streak, color=[UP, UP, ACC, DN], width=.55)
    for b, v in zip(bars, streak):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, str(v), ha="center", color=FG, fontsize=12)
    ax.set_ylabel(ar("خسائر متتالية تُنقص الرصيد للنصف"), color=MUTE)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
if __name__ == "__main__":
    for f in [img_candle_anatomy, img_support_resistance, img_breakeven, img_rsi, img_bollinger, img_trend, img_money]:
        f(f"/home/claude/imgs/{f.__name__[4:]}.png"); print(f.__name__)
 
 
# ================= رسوم الدفعة الأولى =================
def _manual(ax, bars, x0=0, w=0.6):
    for i, (o, h, l, c) in enumerate(bars):
        candle(ax, x0 + i, o, h, l, c, w)
 
 
def img_list(path, title, sub, items, accent=ACC):
    fig, ax = _fig(title, sub)
    ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, len(items) + .4)
    for i, t in enumerate(items):
        y = len(items) - i - .3
        ax.add_patch(plt.Circle((9.2, y), .33, color=accent))
        ax.text(9.2, y, str(i + 1), ha="center", va="center", color=BG, fontsize=13, weight="bold")
        ax.text(8.7, y, ar(t), ha="right", va="center", color=FG, fontsize=13)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_fx_market(path):
    fig, ax = _fig("أكبر سوق مالي في العالم", "حجم التداول اليومي ≈ 9.6 تريليون دولار (BIS، أبريل 2025)")
    names = ["الدولار", "اليورو", "الين", "الجنيه"]
    vals = [89, 28.9, 16.8, 10.2]
    bars = ax.barh(names[::-1], vals[::-1], color=[MUTE, MUTE, MUTE, ACC][::-1] if False else [ACC, MUTE, MUTE, MUTE][::-1], height=.55)
    for b, v in zip(bars, vals[::-1]):
        ax.text(v + 1.5, b.get_y() + b.get_height() / 2, f"{v}%", va="center", color=FG, fontsize=12)
    ax.set_xlim(0, 105); ax.set_xlabel(ar("حصة العملة من الصفقات (كل صفقة لها عملتان)"), color=MUTE)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_participants(path):
    img_list(path, "من يتداول في سوق العملات؟", "من الأكبر إلى الأصغر تأثيراً", [
        "البنوك المركزية: تضع الفائدة وتؤثر في العملة",
        "البنوك الكبرى: صنّاع السوق والسيولة",
        "الشركات: تحوّل العملات لأعمالها وتحمي نفسها من التقلب",
        "الصناديق والمؤسسات: تضارب وتستثمر بأحجام ضخمة",
        "المتداولون الأفراد: حصة صغيرة ولا يحرّكون السعر"])
 
 
def img_pairs(path):
    img_list(path, "الأزواج الرئيسية", "الزوج = العملة الأولى مقابل الثانية (EUR/USD: كم دولاراً لليورو)", [
        "EUR/USD  اليورو / الدولار",
        "USD/JPY  الدولار / الين",
        "GBP/USD  الجنيه / الدولار",
        "USD/CHF  الدولار / الفرنك",
        "AUD/USD  الأسترالي / الدولار",
        "USD/CAD  الدولار / الكندي"])
 
 
def img_binary_payoff(path):
    fig, ax = _fig("الربح والخسارة في الصفقة", "مثال: مبلغ الصفقة 10$ وعائد 85%")
    b = ax.bar([ar("صفقة رابحة"), ar("صفقة خاسرة")], [8.5, -10], color=[UP, DN], width=.5)
    ax.text(0, 9.2, "+8.5$", ha="center", color=FG, fontsize=15, weight="bold")
    ax.text(1, -11.3, "-10$", ha="center", color=FG, fontsize=15, weight="bold")
    ax.axhline(0, color=MUTE, lw=1); ax.set_ylim(-13, 12)
    ax.text(0.5, 3, ar("الخسارة أكبر من الربح:\nلا يكفي أن تصيب 50%"), ha="center", color=ACC, fontsize=11)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_sessions(path):
    fig, ax = _fig("جلسات السوق (توقيت UTC تقريبي)", "السيولة تتركز عند تداخل الجلسات")
    sess = [("طوكيو", 0, 9, MUTE), ("لندن", 7, 16, ACC), ("نيويورك", 12, 21, UP)]
    for i, (n, a, b, c) in enumerate(sess):
        ax.barh(2 - i, b - a, left=a, color=c, height=.5, alpha=.9)
        ax.text((a + b) / 2, 2 - i, ar(n), ha="center", va="center", color=BG, fontsize=12, weight="bold")
    ax.axvspan(12, 16, color=FG, alpha=.12)
    ax.text(14, 2.75, ar("تداخل لندن + نيويورك\nأعلى سيولة"), ha="center", color=FG, fontsize=10)
    ax.set_xlim(0, 24); ax.set_ylim(-.6, 3.4); ax.set_yticks([])
    ax.set_xticks(range(0, 25, 3)); ax.set_xlabel(ar("ساعة UTC (الجزائر = UTC+1)"), color=MUTE)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_otc(path):
    fig, ax = _fig("سوق OTC: من أين يأتي السعر؟", "")
    ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 6)
    def box(x, y, w, h, t, col):
        ax.add_patch(Rectangle((x, y), w, h, color=col, alpha=.25)); ax.add_patch(Rectangle((x, y), w, h, fill=False, ec=col, lw=2))
        ax.text(x + w / 2, y + h / 2, ar(t), ha="center", va="center", color=FG, fontsize=11)
    box(.3, 3.4, 4.2, 1.7, "السوق العادي\nسعر عالمي يراه الجميع\nويمكن التحقق منه", UP)
    box(5.5, 3.4, 4.2, 1.7, "سوق OTC\nسعر تصدره المنصة\nداخل منصتها فقط", DN)
    ax.text(5, 2.2, ar("لهذا لا يمكن لأي طرف خارجي إثبات نتائج OTC"), ha="center", color=ACC, fontsize=12)
    ax.text(5, 1.2, ar("تحقق دائماً من الصفقات داخل حسابك أنت"), ha="center", color=MUTE, fontsize=11)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_verify(path):
    img_list(path, "كيف تتحقق من المنصة؟", "قبل أي إيداع (وفق تنبيه CFTC/SEC)", [
        "ابحث عن ترخيصها لدى جهة رقابية في بلدك",
        "افحص اسم الشركة وعنوانها وشروط السحب",
        "اقرأ تجارب السحب من مصادر مستقلة",
        "لا تعطِ بيانات بطاقتك أو هويتك لمن يتصل بك",
        "إن لم تستطع التحقق: لا ترسل مالاً"])
 
 
def img_fraud(path):
    img_list(path, "ثلاث صور من الاحتيال", "كما حذّرت منها CFTC و SEC", [
        "رفض السحب أو تجاهل الطلبات بعد الإيداع",
        "اتصالات تضغط عليك لإيداع المزيد",
        "تلاعب في الأسعار أو في زمن الصفقة",
        "سرقة بيانات الهوية والبطاقة",
        "وعود بأرباح مضمونة أو نسب خيالية"], accent=DN)
 
 
def img_demo_steps(path):
    img_list(path, "ابدأ بالحساب التجريبي", "أسبوعان على الأقل قبل أي مال حقيقي", [
        "افتح حساباً تجريبياً مجانياً",
        "جرّب أنواع الشارت وأزرار الشراء والبيع",
        "سجّل كل صفقة: السبب والنتيجة",
        "اتبع خطة ثابتة وحجماً ثابتاً للصفقة",
        "انتقل للحقيقي فقط عند استقرار نتائجك"])
 
 
# ---- الدورة 2 ----
def _wave(n=40, seed=4, amp=3, drift=0.0):
    rng = np.random.default_rng(seed)
    x = np.arange(n)
    return 100 + drift * x + amp * np.sin(x / 3.3) + rng.normal(0, .6, n)
 
 
def _ohlc_from_close(c):
    o = np.concatenate([[c[0]], c[:-1]]); h = np.maximum(o, c) + .5; l = np.minimum(o, c) - .5
    return o, h, l, c
 
 
def img_chart_types(path):
    c = _wave(24, seed=9)
    o, h, l, cc = _ohlc_from_close(c)
    fig, axs = plt.subplots(1, 3, figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("أنواع الرسم البياني"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("نفس البيانات بثلاثة أشكال"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    for a in axs:
        a.set_facecolor(BG); a.tick_params(labelleft=False, labelbottom=False, length=0)
        for sp in a.spines.values(): sp.set_color(GRID)
    axs[0].plot(cc, color=ACC, lw=1.8); axs[0].set_title(ar("خطي"), color=FG, fontsize=11)
    for i in range(len(cc)):
        axs[1].plot([i, i], [l[i], h[i]], color=FG, lw=1.2)
        axs[1].plot([i - .3, i], [o[i], o[i]], color=FG, lw=1.2); axs[1].plot([i, i + .3], [cc[i], cc[i]], color=FG, lw=1.2)
    axs[1].set_title(ar("أعمدة"), color=FG, fontsize=11)
    draw_series(axs[2], o, h, l, cc); axs[2].set_title(ar("شموع (الأوضح للمبتدئ)"), color=FG, fontsize=11)
    fig.subplots_adjust(top=0.78, bottom=0.1, left=0.03, right=0.97, wspace=.12)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_timeframes(path):
    rng = np.random.default_rng(12)
    c5 = 100 + np.cumsum(rng.normal(0, .35, 45)); o5 = np.concatenate([[c5[0]], c5[:-1]])
    h5 = np.maximum(o5, c5) + .15; l5 = np.minimum(o5, c5) - .15
    o15 = o5[0::3]; c15 = c5[2::3]; h15 = h5.reshape(-1, 3).max(1); l15 = l5.reshape(-1, 3).min(1)
    fig, axs = plt.subplots(1, 2, figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("الإطار الزمني"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("كل شمعة 15 دقيقة = ثلاث شموع 5 دقائق مجمّعة"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    for a, (o, h, l, c), t in zip(axs, [(o5, h5, l5, c5), (o15, h15, l15, c15)], ["5 دقائق: تفاصيل أكثر وضجيج", "15 دقيقة: صورة أهدأ وأوضح"]):
        a.set_facecolor(BG); a.tick_params(labelleft=False, labelbottom=False, length=0)
        for sp in a.spines.values(): sp.set_color(GRID)
        draw_series(a, o, h, l, c); a.set_title(ar(t), color=FG, fontsize=11)
    fig.subplots_adjust(top=0.78, bottom=0.1, left=0.03, right=0.97, wspace=.1)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_channel(path):
    o, h, l, c = series(60, seed=2, drift=0.35, vol=.8)
    fig, ax = _fig("خطوط الاتجاه والقنوات", "خط يمرّ بالقيعان وخط موازٍ يمرّ بالقمم")
    draw_series(ax, o, h, l, c)
    x = np.arange(len(c)); k = np.polyfit(x, l, 1)
    up = np.polyval(k, x) - .8
    ax.plot(x, up, color=UP, ls="--", lw=1.6)
    ax.plot(x, up + (h - up).max() * .85, color=DN, ls="--", lw=1.6)
    ax.text(34, up[34] - 4.2, ar("دعم الاتجاه"), color=UP, fontsize=10)
    ax.text(10, up[10] + (h - up).max() * .85 + 3, ar("حدّ القناة العلوي"), color=DN, fontsize=10)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_reversal_candles(path):
    fig, axs = plt.subplots(1, 2, figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("شموع الانعكاس"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("تحذّر من احتمال تغيّر الاتجاه (وليست ضماناً)"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    pin = [(10, 10.4, 9.2, 9.4), (9.4, 9.8, 8.6, 8.8), (8.8, 9.2, 8.0, 8.2), (8.2, 8.5, 7.6, 7.8), (7.8, 8.0, 5.8, 7.9), (7.9, 9.0, 7.7, 8.8)]
    eng = [(10, 10.3, 9.3, 9.5), (9.5, 9.7, 8.7, 8.9), (8.9, 9.1, 8.1, 8.3), (8.3, 8.4, 7.6, 7.7), (7.7, 9.4, 7.5, 9.2), (9.2, 10.0, 9.0, 9.9)]
    for a, bars, t in [(axs[0], pin, "Pin Bar: ظل سفلي طويل"), (axs[1], eng, "ابتلاع صاعد: جسم يغطي السابق")]:
        a.set_facecolor(BG); a.tick_params(labelleft=False, labelbottom=False, length=0)
        for sp in a.spines.values(): sp.set_color(GRID)
        _manual(a, bars, w=.55); a.set_title(ar(t), color=FG, fontsize=11); a.set_xlim(-.7, 5.7)
    fig.subplots_adjust(top=0.78, bottom=0.1, left=0.03, right=0.97, wspace=.1)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_continuation(path):
    fig, ax = _fig("شموع الاستمرار", "توقّف قصير ثم يكمل السعر اتجاهه")
    bars = [(100, 101.2, 99.8, 101), (101, 102.4, 100.8, 102.2), (102.2, 103.5, 102, 103.3), (103.3, 103.6, 102.9, 103.1),
            (103.1, 103.5, 102.8, 103.2), (103.2, 103.5, 102.9, 103.0), (103, 104.8, 102.9, 104.6), (104.6, 106, 104.4, 105.8)]
    _manual(ax, bars)
    ax.add_patch(Rectangle((2.6, 102.7), 2.8, 1, fill=False, ec=ACC, lw=1.6, ls="--"))
    ax.text(4, 104.2, ar("استراحة قصيرة\n(شموع صغيرة)"), ha="center", color=ACC, fontsize=10)
    ax.annotate(ar("استمرار الصعود"), (6.4, 104.6), (4.6, 105.8), color=UP, fontsize=11, arrowprops=dict(arrowstyle="->", color=UP))
    ax.set_xlim(-.7, 7.7)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_patterns(path):
    fig, axs = plt.subplots(1, 2, figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("أنماط الرسم الشهيرة"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("الأنماط احتمالات وليست وعوداً"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    x = np.arange(0, 100)
    # القمتان
    y1 = np.interp(x, [0, 15, 30, 45, 60, 75, 99], [3, 8, 5.2, 8, 3, 2, 0.6])
    # المثلث
    y2 = 5 + 3 * np.exp(-x / 38) * np.sin(x / 4.5)
    for a, y, t in [(axs[0], y1, "القمتان (Double Top)"), (axs[1], y2, "مثلث متضيّق")]:
        a.set_facecolor(BG); a.tick_params(labelleft=False, labelbottom=False, length=0)
        for sp in a.spines.values(): sp.set_color(GRID)
        a.plot(x, y, color=ACC, lw=2); a.set_title(ar(t), color=FG, fontsize=11)
    axs[0].axhline(5.2, color=DN, ls="--", lw=1.3); axs[0].text(52, 5.4, ar("خط العنق: كسره = إشارة هبوط محتملة"), color=DN, fontsize=8)
    axs[1].plot(x, 5 + 3 * np.exp(-x / 38), color=DN, ls="--"); axs[1].plot(x, 5 - 3 * np.exp(-x / 38), color=UP, ls="--")
    fig.subplots_adjust(top=0.78, bottom=0.1, left=0.03, right=0.97, wspace=.1)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_breakout(path):
    fig, axs = plt.subplots(1, 2, figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("الكسر والكسر الكاذب"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("لا تدخل لمجرد لمس المستوى: انتظر إغلاق شمعة"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    real = [(100, 100.6, 99.8, 100.4), (100.4, 100.9, 100.1, 100.2), (100.2, 100.8, 99.9, 100.5), (100.5, 100.9, 100.2, 100.3),
            (100.3, 102.0, 100.2, 101.8), (101.8, 103.2, 101.6, 103.0), (103, 104.1, 102.8, 103.9)]
    fake = [(100, 100.6, 99.8, 100.4), (100.4, 100.9, 100.1, 100.2), (100.2, 100.8, 99.9, 100.5), (100.5, 100.9, 100.2, 100.3),
            (100.3, 101.6, 100.2, 100.5), (100.5, 100.7, 99.3, 99.5), (99.5, 99.8, 98.4, 98.6)]
    for a, bars, t, col in [(axs[0], real, "كسر حقيقي: إغلاق ثابت فوق المستوى", UP), (axs[1], fake, "كسر كاذب: يعود السعر تحت المستوى", DN)]:
        a.set_facecolor(BG); a.tick_params(labelleft=False, labelbottom=False, length=0)
        for sp in a.spines.values(): sp.set_color(GRID)
        _manual(a, bars, w=.55); a.axhline(100.95, color=ACC, ls="--", lw=1.4); a.set_title(ar(t), color=col, fontsize=10); a.set_xlim(-.7, 6.7)
    fig.subplots_adjust(top=0.78, bottom=0.1, left=0.03, right=0.97, wspace=.1)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
IMAGES = {
    "fx_market": img_fx_market, "participants": img_participants, "pairs": img_pairs,
    "binary_payoff": img_binary_payoff, "breakeven": img_breakeven, "sessions": img_sessions,
    "otc": img_otc, "verify": img_verify, "fraud": img_fraud, "demo_steps": img_demo_steps,
    "chart_types": img_chart_types, "candle_anatomy": img_candle_anatomy, "timeframes": img_timeframes,
    "trend": img_trend, "support_resistance": img_support_resistance, "channel": img_channel,
    "reversal_candles": img_reversal_candles, "continuation": img_continuation,
    "patterns": img_patterns, "breakout": img_breakout, "money": img_money, "rsi": img_rsi, "bollinger": img_bollinger,
}
 
 
# ================= رسوم الدفعة الثانية =================
def img_martingale(path):
    fig, ax = _fig("مضاعفة المبلغ بعد الخسارة", "كل خسارة تفرض مبلغاً أكبر في الصفقة التالية")
    st = [5, 10, 20, 40, 80]
    bars = ax.bar([f"{i+1}" for i in range(5)], st, color=[DN] * 4 + ["#7f1d1d"], width=.55)
    for b, v in zip(bars, st):
        ax.text(b.get_x() + b.get_width() / 2, v + 2, f"{v}$", ha="center", color=FG, fontsize=12)
    ax.axhline(25, color=ACC, ls="--", lw=1.4)
    ax.text(-0.3, 29, ar("رصيدك بعد 4 خسائر: 25 دولار"), color=ACC, fontsize=10, ha="left")
    ax.set_xlabel(ar("رقم الصفقة"), color=MUTE)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_ma(path):
    import pandas as pd
    o, h, l, c = series(110, seed=12, drift=0.12, vol=1.0)
    c = c + 4 * np.sin(np.linspace(0, 6, len(c)))
    o = np.concatenate([[c[0]], c[:-1]]); h = np.maximum(o, c) + .4; l = np.minimum(o, c) - .4
    s = pd.Series(c)
    fig, ax = _fig("المتوسط المتحرك", "يمسّح الحركة ويُظهر الاتجاه (متأخر دائماً عن السعر)")
    draw_series(ax, o, h, l, c)
    ax.plot(s.rolling(10).mean(), color=ACC, lw=1.6, label="MA 10")
    ax.plot(s.rolling(30).mean(), color="#60a5fa", lw=1.6, label="MA 30")
    ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=FG, fontsize=9, loc="upper left")
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_macd(path):
    import pandas as pd
    o, h, l, c = series(110, seed=31, vol=1.0)
    c = c + 6 * np.sin(np.linspace(0, 10, len(c)))
    o = np.concatenate([[c[0]], c[:-1]]); h = np.maximum(o, c) + .4; l = np.minimum(o, c) - .4
    s = pd.Series(c); macd = s.ewm(span=12).mean() - s.ewm(span=26).mean(); sig = macd.ewm(span=9).mean(); hist = macd - sig
    fig = plt.figure(figsize=(8, 4.5), dpi=150); fig.patch.set_facecolor(BG)
    fig.text(0.5, 0.95, ar("مؤشر MACD"), color=FG, fontsize=17, ha="center", va="top", weight="bold")
    fig.text(0.5, 0.885, ar("تقاطع الخطين والمدرج يقيسان قوة الزخم"), color=MUTE, fontsize=10, ha="center", va="top")
    fig.text(0.5, 0.015, ar("مثال توضيحي للتعليم فقط — ليس نتيجة صفقة حقيقية"), color=MUTE, fontsize=8, ha="center")
    a1 = fig.add_axes([0.06, 0.38, 0.91, 0.42]); a2 = fig.add_axes([0.06, 0.1, 0.91, 0.24], sharex=a1)
    for a in (a1, a2):
        a.set_facecolor(BG); a.grid(color=GRID, lw=.6); a.tick_params(colors=MUTE, labelsize=8)
        for sp in a.spines.values(): sp.set_color(GRID)
    draw_series(a1, o, h, l, c)
    a2.bar(range(len(hist)), hist, color=[UP if v >= 0 else DN for v in hist], width=.7)
    a2.plot(macd, color=ACC, lw=1.2); a2.plot(sig, color="#60a5fa", lw=1.2); a1.tick_params(labelbottom=False)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def img_winrate(path):
    fig, ax = _fig("نسبة الفوز مقابل نقطة التعادل", "مثال: عائد المنصة 85%")
    labs = ["نقطة التعادل", "نتيجة اختبارنا (58–61%)", "وعد «95% مضمونة»"]
    vals = [54.1, 59.5, 95]
    cols = [ACC, UP, DN]
    bars = ax.bar([ar(t) for t in labs], vals, color=cols, width=.5)
    for b, v, t in zip(bars, vals, ["54.1%", "≈59%", "95% ؟"]):
        ax.text(b.get_x() + b.get_width() / 2, v + 2, t, ha="center", color=FG, fontsize=12)
    ax.set_ylim(0, 110)
    ax.text(0.5, 0.88, ar("اختبار على بيانات الماضي لا يضمن المستقبل"), transform=ax.transAxes, ha="center", color=MUTE, fontsize=9)
    fig.savefig(path, facecolor=BG); plt.close(fig)
 
 
def _L(title, sub, items, accent=ACC):
    return lambda path: img_list(path, title, sub, items, accent)
 
 
IMAGES.update({
    "martingale": img_martingale, "ma": img_ma, "macd": img_macd, "winrate": img_winrate,
    "psychology": _L("الخوف والطمع", "عدوّا المتداول الأولان", [
        "الطمع: رفع المبلغ بعد ربحتين متتاليتين",
        "الخوف: إغلاق الصفقة مبكراً أو التردد في الدخول",
        "الانتقام: مطاردة الخسارة بصفقة أكبر",
        "الملل: صفقات بلا سبب لمجرد الوجود أمام الشاشة",
        "العلاج: خطة مكتوبة وحجم ثابت وسجل صفقات"], DN),
    "plan": _L("خطة التداول المكتوبة", "ورقة واحدة تجيب عن هذه الأسئلة", [
        "ما الأزواج والإطار الزمني الذي أتداوله؟",
        "ما شروط الدخول بالتحديد؟",
        "كم أخاطر في الصفقة (1% إلى 2%)؟",
        "كم صفقة خاسرة متتالية توقفني اليوم؟",
        "متى أراجع الخطة؟ (أسبوعياً لا يومياً)"]),
    "journal": _L("سجل الصفقات", "ما لا يُقاس لا يتحسّن", [
        "التاريخ والزوج والإطار الزمني",
        "الاتجاه والمبلغ والنتيجة",
        "سبب الدخول بجملة واحدة",
        "هل التزمت بالخطة؟ (نعم / لا)",
        "راجع السجل كل أسبوع بعد 30 صفقة على الأقل"]),
    "leverage": _L("الرافعة المالية", "في الفوركس تكبّر الربح والخسارة معاً", [
        "رافعة 1:100 تعني التحكم بمبلغ يعادل 100 ضعف رصيدك",
        "حركة صغيرة عكسية قد تمسح جزءاً كبيراً من الرصيد",
        "كلما زادت الرافعة قلّ هامش الخطأ",
        "قد يُغلق الوسيط مراكزك عند نفاد الهامش",
        "للمبتدئ: رافعة منخفضة وحجم صغير"], DN),
    "spread": _L("السبريد والتكاليف", "الفرق بين سعر الشراء وسعر البيع", [
        "السبريد = الفارق بين سعري البيع والشراء",
        "تدفعه عند كل صفقة، حتى لو لم تربح",
        "يتسع وقت الأخبار الكبرى وآخر اليوم",
        "في الأزواج الرئيسية يكون عادة أضيق",
        "التكاليف الصغيرة تتراكم مع كثرة الصفقات"]),
    "news": _L("الأخبار الاقتصادية", "أحداث قد تحرّك السعر بسرعة", [
        "قرارات الفائدة وتصريحات البنوك المركزية",
        "تقرير الوظائف الأمريكي (NFP) وبيانات التضخم",
        "الحركة وقت الخبر سريعة ويصعب التنبؤ بها",
        "السبريد يتسع والسعر قد يقفز",
        "للمبتدئ: لا تتداول لحظة صدور الخبر الكبير"], ACC),
    "central_banks": _L("البنوك المركزية والفائدة", "أهم عامل في قيمة العملة على المدى المتوسط", [
        "الفائدة المرتفعة تجذب المستثمرين غالباً",
        "التضخم المرتفع قد يدفع البنك لرفع الفائدة",
        "قرار الفائدة وتوقعات السوق يهمّان معاً",
        "الاحتياطي الفيدرالي يؤثر في الدولار عالمياً",
        "تابع التقويم الاقتصادي وتصريحات البنك"]),
    "evaluate_source": _L("كيف تقيّم قناة إشارات؟", "قبل أن تتبع أي أحد", [
        "هل تنشر الخسائر كما تنشر الأرباح؟",
        "هل نتائجها مسجّلة ويمكن التحقق منها؟",
        "هل تعد بربح مضمون أو بنسب خيالية؟",
        "هل تضغط عليك للإيداع السريع؟",
        "جرّب إشاراتها على تجريبي قبل أي مال حقيقي"], DN),
    "confluence": _L("تلاقي الإشارات", "كلما اتفقت أدوات مستقلة زادت الثقة قليلاً", [
        "مستوى دعم أو مقاومة قريب",
        "نمط شمعة انعكاسية عنده",
        "RSI في منطقة مبالغ فيها",
        "اتجاه الإطار الأكبر لا يعارض",
        "لا يوجد خبر كبير قريب"]),
    "overfitting": _L("الإفراط في ملاءمة الاستراتيجية", "أخطر فخ في اختبار الاستراتيجيات", [
        "تضبط الأرقام حتى تنجح على بيانات الماضي",
        "فتبدو ممتازة ثم تفشل في السوق الحقيقي",
        "قلّل عدد القواعد والمعاملات",
        "اختبر على فترة لم تستعملها في الضبط",
        "أي نتيجة تبدو «مثالية» تستدعي الشك"], DN),
    "trend_vs_range": _L("مع الاتجاه أم ضده؟", "فلسفتان لكل منهما سوق مناسب", [
        "مع الاتجاه: ينجح عند الحركة القوية الواضحة",
        "ضد الاتجاه (ارتداد): ينجح في السوق العرضي",
        "الارتداد يخسر كثيراً أمام اتجاه قوي",
        "حدّد حالة السوق قبل اختيار الأسلوب",
        "لا يوجد أسلوب ينجح في كل الأحوال"]),
    "multi_tf": _L("تعدد الأطر الزمنية", "الإطار الأكبر يرسم الصورة والأصغر يحدد التوقيت", [
        "ابدأ بالإطار الأكبر (ساعة) لتحديد الاتجاه",
        "حدّد مستويات الدعم والمقاومة الرئيسية",
        "انزل للإطار الأصغر (5–15 دقيقة) للدخول",
        "لا تدخل ضد اتجاه الإطار الأكبر",
        "لا تغيّر الإطار بعد كل خسارة"]),
    "weekly_review": _L("المراجعة الأسبوعية", "عشر دقائق تغيّر نتائجك", [
        "كم صفقة؟ كم ربحت وكم خسرت؟",
        "كم مرة التزمت بالخطة؟",
        "ما أكثر خطأ تكرر هذا الأسبوع؟",
        "غيّر شيئاً واحداً فقط للأسبوع القادم",
        "لا تغيّر الخطة بسبب أيام قليلة"]),
})
 
 
# ---- الدورة 3 (صور قوائم) ----
C3_DATA = {
 "c3_1": [
  "كيف تقرأ إشارة التداول؟",
  "أربع معلومات في كل إشارة",
  [
   "الزوج: مثل EUR/USD",
   "الاتجاه: CALL صعود أو PUT هبوط",
   "وقت الدخول: بداية الشمعة القادمة",
   "المدة: 5 دقائق في إشاراتنا",
   "الإشارة تحليل وليست أمراً أو ضماناً"
  ],
  "ACC"
 ],
 "c3_2": [
  "التوقيت: UTC وتوقيت المنصة",
  "أكثر سبب لدخول شمعة خاطئة",
  [
   "إشاراتنا بتوقيت UTC",
   "منصتك قد تعرض توقيتاً آخر",
   "الجزائر UTC+1 طوال السنة",
   "غيّر توقيت الشارت من إعدادات المنصة",
   "قارن ساعة الإشارة بساعة الشارت قبل الدخول"
  ],
  "ACC"
 ],
 "c3_3": [
  "الدخول قبل إغلاق الشمعة",
  "لا تتصرف على شمعة لم تُغلق",
  [
   "الشمعة المفتوحة تتغير كل ثانية",
   "الإشارة تُحسب على شمعة مغلقة",
   "الدخول يكون عند بداية الشمعة التالية",
   "لا تدخل في منتصف الشمعة",
   "التأخر الكبير يغيّر السعر عن الإشارة"
  ],
  "ACC"
 ],
 "c3_4": [
  "ما معنى التعويض؟",
  "مضاعفة الصفقة بعد الخسارة",
  [
   "تدخل بمبلغ أكبر بعد الخسارة",
   "هدفه استرجاع الخسارة وربح بسيط",
   "يرفع نسبة النجاح لأنك تعطي نفسك فرصاً",
   "لكن خسارة السلسلة كاملة مكلفة جداً",
   "لا تستعمله بمبلغ لا تتحمل خسارته"
  ],
  "ACC"
 ],
 "c3_5": [
  "الصفقة الأولى مقابل الإجمالي",
  "الرقم الأصدق لقوة أي استراتيجية",
  [
   "الإجمالي يشمل أرباح التعويض",
   "الصفقة الأولى هي الاستراتيجية نفسها",
   "قارنها بنقطة التعادل (~54%)",
   "إجمالي مرتفع لا يعني ربحاً مضموناً",
   "اسأل أي قناة: كم نسبة الصفقة الأولى؟"
  ],
  "ACC"
 ],
 "c3_6": [
  "كيف تقرأ الملخص اليومي؟",
  "أرقام اليوم بلا تجميل",
  [
   "عدد الإشارات المنتهية",
   "ربح من الصفقة الأولى",
   "ربح بعد التعويض",
   "خسارة بعد التعويض",
   "قارن النسبة بنقطة التعادل لا بـ50%"
  ],
  "ACC"
 ],
 "c3_7": [
  "لماذا يوم واحد لا يثبت شيئاً؟",
  "حجم العينة",
  [
   "20 صفقة عينة صغيرة جداً",
   "الحظ يصنع أياماً ممتازة وأخرى سيئة",
   "نحتاج مئات الصفقات للحكم",
   "قيّم أسبوعاً وشهراً لا يوماً",
   "نفس القاعدة تنطبق على أي قناة"
  ],
  "ACC"
 ],
 "c3_8": [
  "الحساب التجريبي لاختبار الإشارات",
  "قبل أي مال حقيقي",
  [
   "افتح حساباً تجريبياً مجانياً",
   "اتبع 50 إشارة على الأقل",
   "سجّل كل نتيجة في دفترك",
   "احسب نسبة الصفقة الأولى",
   "إن لم تتجاوز التعادل فلا تنتقل للحقيقي"
  ],
  "ACC"
 ],
 "c3_9": [
  "عطلة السوق وأصول OTC",
  "لماذا لا إشارات في نهاية الأسبوع",
  [
   "الفوركس يُغلق الجمعة 22:00 UTC",
   "يفتح الأحد 22:00 UTC تقريباً",
   "في العطلة تظهر أصول OTC",
   "أسعار OTC تحددها المنصة لا السوق",
   "لا بيانات حقيقية = لا إشارات صادقة"
  ],
  "ACC"
 ],
 "c3_10": [
  "ساعات النشاط والسيولة",
  "متى يتحرك السوق؟",
  [
   "الجلسة الآسيوية: هادئة غالباً",
   "لندن: بداية سيولة قوية",
   "تداخل لندن ونيويورك: الأنشط",
   "آخر الجمعة: سيولة ضعيفة",
   "اختر ساعاتك ولا تتداول طوال اليوم"
  ],
  "ACC"
 ],
 "c3_11": [
  "ارتباط الأزواج",
  "لا تضاعف مخاطرتك بدون أن تدري",
  [
   "EUR/USD وGBP/USD يتحركان معاً غالباً",
   "صفقتان عليهما قد تكونان صفقة واحدة",
   "الدولار طرف مشترك في كثير منها",
   "التنويع الحقيقي أصعب مما يبدو",
   "قلّل الحجم إذا فتحت أكثر من صفقة"
  ],
  "ACC"
 ],
 "c3_12": [
  "التقلب: لماذا تختلف الأيام؟",
  "ليست كل الأيام متشابهة",
  [
   "التقلب = حجم حركة السعر",
   "الأخبار ترفعه فجأة",
   "اليوم الهادئ يقلّل الإشارات",
   "اليوم المتقلب يزيد الإشارات والمخاطرة",
   "لا تقارن يومين مختلفين في الظروف"
  ],
  "ACC"
 ],
 "c3_13": [
  "حدّ الخسارة اليومي",
  "قاعدة تحميك من نفسك",
  [
   "حدد حداً قبل أن تبدأ",
   "مثال: 3 صفقات خاسرة أو 5% من الرصيد",
   "عند بلوغه أغلق المنصة",
   "لا تعدّل الحد بعد الخسارة",
   "غداً يوم جديد وفرص جديدة"
  ],
  "ACC"
 ],
 "c3_14": [
  "أخطاء المبتدئين الخمسة",
  "قوائم تتكرر عند الجميع",
  [
   "مبلغ كبير من أول يوم",
   "مضاعفة المبلغ بعد كل خسارة",
   "تجاهل الحساب التجريبي",
   "اتباع قناة بلا تحقق",
   "عدم تسجيل الصفقات"
  ],
  "ACC"
 ],
 "c3_15": [
  "التداول والإدمان",
  "حين يتحول إلى قمار",
  [
   "تتداول لتعويض خسارة أو هرباً من ضيق",
   "تخفي الأمر عن أهلك",
   "تستدين أو تستعمل مالاً لا تملكه",
   "لا تستطيع التوقف رغم رغبتك",
   "اطلب المساعدة ولا تنتظر"
  ],
  "ACC"
 ],
 "c3_16": [
  "القانون في بلدك",
  "تحقق قبل أن تبدأ",
  [
   "قوانين التداول تختلف من بلد لآخر",
   "بعض الدول تمنع الخيارات الثنائية",
   "تحقق من ترخيص الوسيط",
   "اقرأ شروط المنصة والسحب",
   "ما نقدمه تعليم وليس استشارة قانونية"
  ],
  "ACC"
 ],
 "c3_17": [
  "الدفتر الأسبوعي: أرقامك أنت",
  "ما تقيسه تتحسن فيه",
  [
   "سجّل الصفقة الأولى منفصلة",
   "سجّل التعويض إن حدث",
   "سجّل شعورك قبل الدخول",
   "احسب النسب نهاية الأسبوع",
   "غيّر شيئاً واحداً فقط"
  ],
  "ACC"
 ],
 "c3_18": [
  "خطة الأسبوع الأول",
  "من التجريبي إلى الحقيقي بهدوء",
  [
   "الأيام 1 إلى 3: تجريبي فقط",
   "اليوم 4: راجع نسبة الصفقة الأولى",
   "إن تجاوزت التعادل: مبلغ صغير جداً",
   "مبلغ تقبل خسارته كاملاً",
   "ارفع الحجم ببطء وبعد شهر"
  ],
  "ACC"
 ],
 "c3_19": [
  "الإعلانات المضللة",
  "كيف تكشف الكذب بسرعة",
  [
   "أرباح مضمونة أو بلا خسارة",
   "لقطات شاشة لرابحة فقط",
   "ضغط للإيداع الآن",
   "نتائج لا يمكن التحقق منها",
   "وعود بالثراء السريع"
  ],
  "ACC"
 ],
 "c3_20": [
  "ماذا بعد الدورات الثلاث؟",
  "الطريق إلى التقدم الحقيقي",
  [
   "طبّق ما تعلمت على التجريبي",
   "سجّل صفقاتك وراجعها أسبوعياً",
   "لا تعتمد على قناة واحدة",
   "تعلّم ببطء وتحقق دائماً",
   "التداول مهارة تحتاج أشهراً"
  ],
  "ACC"
 ]
}
for _k, (_t, _s, _items, _a) in C3_DATA.items():
    IMAGES[_k] = _L(_t, _s, _items, DN if _a == 'DN' else ACC)
 
