#!/usr/bin/env python3
"""PrivateAnalytics - منصة تحليلات الأسهم (السعودية + أمريكا). بدون مكتبات خارجية.
محلياً: python3 server.py  ثم  http://localhost:8000
على Render: Start Command = python server.py"""
import json, os, time, threading, urllib.request
from urllib.parse import urlparse, parse_qs, quote
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
TTL = 45
MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]

# الرمز,الاسم,القطاع  (لإضافة أسهم: ملف symbols.txt للسعودي أو symbols_us.txt للأمريكي)
BUILTIN = """2222,أرامكو السعودية,الطاقة
2223,لوبريف,الطاقة
2380,بترو رابغ,الطاقة
1120,مصرف الراجحي,البنوك
1180,الأهلي,البنوك
1150,الإنماء,البنوك
1010,بنك الرياض,البنوك
1060,الأول,البنوك
1140,البلاد,البنوك
1050,السعودي الفرنسي,البنوك
1030,السعودي للاستثمار,البنوك
1020,بنك الجزيرة,البنوك
1211,معادن,المواد
2010,سابك,المواد
2350,كيان السعودية,المواد
2310,سبكيم,المواد
2020,سابك للمغذيات,المواد
2290,ينساب,المواد
2060,التصنيع,المواد
3030,أسمنت السعودية,المواد
7010,اس تي سي,الاتصالات
7020,موبايلي,الاتصالات
7030,زين السعودية,الاتصالات
2082,أكوا باور,المرافق
5110,كهرباء السعودية,المرافق
4013,سليمان الحبيب,الرعاية الصحية
4002,المواساة,الرعاية الصحية
4004,دلة الصحية,الرعاية الصحية
4164,النهدي,الرعاية الصحية
4190,جرير,التجزئة
4003,إكسترا,التجزئة
4001,أسواق العثيم,التجزئة
4240,سينومي ريتيل,التجزئة
2280,المراعي,الأغذية
2050,صافولا,الأغذية
6010,نادك,الأغذية
4030,البحري,النقل
4321,سينومي سنترز,العقار
4020,العقارية,العقار
4300,دار الأركان,العقار
1111,مجموعة تداول,الخدمات المالية
8010,التعاونية,التأمين"""

US = """AAPL,أبل,التقنية
MSFT,مايكروسوفت,التقنية
NVDA,إنفيديا,التقنية
GOOGL,ألفابت (جوجل),التقنية
META,ميتا,التقنية
AVGO,برودكوم,التقنية
AMD,إيه إم دي,التقنية
INTC,إنتل,التقنية
ORCL,أوراكل,التقنية
CRM,سيلزفورس,التقنية
AMZN,أمازون,التجزئة
WMT,وولمارت,التجزئة
COST,كوستكو,التجزئة
HD,هوم ديبو,التجزئة
NKE,نايكي,التجزئة
TSLA,تسلا,السيارات
JPM,جي بي مورغان,البنوك
BAC,بنك أوف أمريكا,البنوك
V,فيزا,الخدمات المالية
MA,ماستركارد,الخدمات المالية
PYPL,باي بال,الخدمات المالية
XOM,إكسون موبيل,الطاقة
CVX,شيفرون,الطاقة
UNH,يونايتد هيلث,الرعاية الصحية
LLY,إيلي ليلي,الرعاية الصحية
JNJ,جونسون آند جونسون,الرعاية الصحية
PFE,فايزر,الرعاية الصحية
ABBV,آب في,الرعاية الصحية
KO,كوكاكولا,الأغذية
PEP,بيبسي,الأغذية
MCD,ماكدونالدز,الأغذية
NFLX,نتفلكس,الإعلام
DIS,ديزني,الإعلام
BA,بوينغ,الصناعة
CAT,كاتربيلر,الصناعة"""


import re, html, http.cookiejar, gzip

SECT = {"Information Technology": "التقنية", "Financials": "المالية", "Health Care": "الرعاية الصحية",
        "Consumer Discretionary": "السلع الكمالية", "Consumer Staples": "السلع الأساسية", "Industrials": "الصناعة",
        "Energy": "الطاقة", "Utilities": "المرافق", "Materials": "المواد", "Real Estate": "العقار",
        "Communication Services": "الاتصالات والإعلام"}
RANGES = [(1010, 1340), (2001, 2400), (3001, 3100), (4001, 4370), (5001, 5120), (6001, 6100), (7001, 7300), (8001, 8330)]


def load_symbols(m):
    rows, seen = [], set()
    texts = [BUILTIN if m == "sa" else US]
    p = os.path.join(HERE, "symbols.txt" if m == "sa" else "symbols_us.txt")
    if os.path.exists(p):
        texts.append(open(p, encoding="utf-8").read())
    for t in texts:
        for line in t.splitlines():
            a = [x.strip() for x in line.split(",")]
            if not a or not a[0] or a[0].startswith("#") or a[0] in seen:
                continue
            seen.add(a[0])
            rows.append((a[0], a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else "أخرى", m))
    return rows


_c = {}


def yget(url, ttl=0):
    now = time.time()
    if ttl and url in _c and now - _c[url][0] < ttl:
        return _c[url][1]
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        d = json.load(r)
    if ttl:
        _c[url] = (now, d)
    return d


def fetch(sym, rng):
    return yget(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym)}?range={rng}&interval=1d")["chart"]["result"][0]


def series(res):
    q = res["indicators"]["quote"][0]
    out = []
    for i, t in enumerate(res.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        g = lambda k, d: q[k][i] if q[k][i] is not None else d
        out.append((t, g("open", c), g("high", c), g("low", c), c, g("volume", 0)))
    return out


def label(t):
    lt = time.gmtime(t)
    return f"{lt.tm_mday} {MONTHS[lt.tm_mon - 1]}"


avg = lambda a: sum(a) / len(a) if a else 0


def rsi(c, n=14):
    d = [c[i] - c[i - 1] for i in range(len(c) - n, len(c))]
    g = sum(x for x in d if x > 0) / n
    l = -sum(x for x in d if x < 0) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def ema(a, n):
    k, e, o = 2 / (n + 1), a[0], [a[0]]
    for x in a[1:]:
        e = x * k + e * (1 - k)
        o.append(e)
    return o


def pats(O, H, L, C, V):
    """محرك النماذج الفنية: يرجع قائمة [الاسم, الاتجاه(1/-1/0), الاستراتيجية, الوزن]"""
    n, p, P = len(C), C[-1], []
    add = lambda name, b, st, w: P.append([name, b, st, w])
    s20 = avg(C[-20:])
    s50 = avg(C[-50:]) if n >= 50 else None
    av = avg(V[-21:-1])
    vr = V[-1] / av if av else 0
    chg = (p / C[-2] - 1) * 100
    r = rsi(C)
    if vr >= 2 and chg > 0:
        add("دخول سيولة مفاجئة", 1, "liq", 2)
    elif vr >= 2 and chg < 0:
        add("خروج سيولة / ضغط بيعي", -1, "liq", -2)
    hi, lo = max(C[-21:-1]), min(C[-21:-1])
    bv = " بسيولة" if vr >= 1.5 else ""
    if p > hi:
        add("اختراق مقاومة 20 يوم" + bv, 1, "brk", 3 if bv else 2)
    elif p < lo:
        add("كسر دعم 20 يوم" + bv, -1, "brk", -3 if bv else -2)
    if n >= 55:
        for k in range(3):
            e = n - k
            a1, b1, a0, b0 = avg(C[e - 20:e]), avg(C[e - 50:e]), avg(C[e - 21:e - 1]), avg(C[e - 51:e - 1])
            if a0 <= b0 and a1 > b1:
                add("تقاطع ذهبي (20/50)", 1, "cross", 2)
                break
            if a0 >= b0 and a1 < b1:
                add("تقاطع الموت (20/50)", -1, "cross", -2)
                break
    if n >= 35:
        m = [a - b for a, b in zip(ema(C, 12), ema(C, 26))]
        sg = ema(m, 9)
        for k in (1, 2):
            if m[-k] > sg[-k] and m[-k - 1] <= sg[-k - 1]:
                add("تقاطع ماكد صاعد", 1, "cross", 1)
                break
            if m[-k] < sg[-k] and m[-k - 1] >= sg[-k - 1]:
                add("تقاطع ماكد هابط", -1, "cross", -1)
                break
    if r < 30:
        add("تشبّع بيعي (RSI)", 1, "rev", 1)
    elif r > 70:
        add("تشبّع شرائي (RSI)", -1, "rev", -1)
    o, h, l, c = O[-1], H[-1], L[-1], C[-1]
    body, rg = abs(c - o), (h - l) or 1e-9
    low_s, up_s = min(o, c) - l, h - max(o, c)
    if C[-2] < O[-2] and c > o and c >= O[-2] and o <= C[-2]:
        add("ابتلاع شرائي (شمعة)", 1, "rev", 2)
    elif C[-2] > O[-2] and c < o and c <= O[-2] and o >= C[-2]:
        add("ابتلاع بيعي (شمعة)", -1, "rev", -2)
    elif body > 0 and low_s >= 2 * body and up_s <= 0.6 * body and p < s20:
        add("مطرقة (انعكاس صاعد)", 1, "rev", 1)
    elif body > 0 and up_s >= 2 * body and low_s <= 0.6 * body and p > s20:
        add("نجمة الشهاب (انعكاس هابط)", -1, "rev", -1)
    elif body <= 0.1 * rg:
        add("دوجي (تردد)", 0, "rev", 0)
    if s50:
        if p > s20 > s50:
            add("اتجاه صاعد", 1, "trend", 1)
        elif p < s20 < s50:
            add("اتجاه هابط", -1, "trend", -1)
    return P, r, vr, s20, s50


def sig(score):
    return "شراء" if score >= 2 else "بيع" if score <= -2 else "محايد"


def analyze(row):
    code, name, sector, m = row
    sym = code + ".SR" if m == "sa" else code
    try:
        res = fetch(sym, "6mo")
        s = series(res)
        if len(s) < 25:
            return None
        T, O, H, L, C, V = [list(x) for x in zip(*s)]
        P, r, vr, _, _ = pats(O, H, L, C, V)
        score = sum(x[3] for x in P)
        return {"sym": sym, "code": code, "name": name or res["meta"].get("shortName") or code, "sector": sector,
                "price": round(C[-1], 2), "chg": round((C[-1] / C[-2] - 1) * 100, 2), "vol": V[-1],
                "value": round(C[-1] * V[-1]), "rsi": round(r, 1), "vr": round(vr, 2), "score": score,
                "signal": sig(score), "cap": CAP.get(code, ""), "dh": round(H[-1], 2), "dl": round(L[-1], 2), "gap": round((O[-1] / C[-2] - 1) * 100, 2), "pats": P, "closes": C[-30:], "ts": T[-30:]}
    except Exception:
        return None


def index(sym):
    s = series(fetch(sym, "2mo"))[-30:]
    c = [x[4] for x in s]
    return {"price": round(c[-1], 2), "chg": round((c[-1] / c[-2] - 1) * 100, 2),
            "vals": [round(x, 2) for x in c], "dates": [label(x[0]) for x in s]}


def proxy(S):
    full = [x for x in S if len(x.get("closes", [])) >= 30]
    if not full:
        return None
    vals = [avg([x["closes"][i] / x["closes"][0] for x in full]) * 100 for i in range(30)]
    return {"price": round(vals[-1], 2), "chg": round((vals[-1] / vals[-2] - 1) * 100, 2),
            "vals": [round(v, 2) for v in vals], "dates": [label(t) for t in full[0]["ts"]], "approx": True}


# ---------- بناء قائمة الأسهم (الشمولية) ----------
disc = []


def probe(code):
    try:
        r = fetch(f"{code}.SR", "5d")
        return (str(code), r["meta"].get("shortName") or str(code), "أخرى", "sa") if series(r) else None
    except Exception:
        return None


def discover():
    """يكتشف باقي أسهم تداول تلقائياً بتجربة نطاقات الرموز (مرة وحدة)."""
    have = {r[0] for r in load_symbols("sa")}
    with ThreadPoolExecutor(10) as ex:
        for r in ex.map(probe, [c for a, b in RANGES for c in range(a, b + 1) if str(c) not in have]):
            if r:
                disc.append(r)


def sp500():
    try:
        req = urllib.request.Request("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=UA)
        t = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        out = []
        for tr in t.split('id="constituents"')[1].split("</table>")[0].split("<tr>")[2:]:
            td = [html.unescape(re.sub(r"<.*?>", "", x, flags=re.S)).strip() for x in re.findall(r"<td.*?>(.*?)</td>", tr, re.S)]
            if len(td) >= 3:
                out.append((td[0].replace(".", "-"), td[1], SECT.get(td[2], "أخرى"), "us"))
        return out if len(out) > 300 else []
    except Exception:
        return []


CAP = {}


def wiki(slug, cap):
    try:
        req = urllib.request.Request(f"https://en.wikipedia.org/wiki/List_of_{slug}_companies", headers=UA)
        t = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        out = []
        for tr in t.split('id="constituents"')[1].split("</table>")[0].split("<tr>")[2:]:
            td = [html.unescape(re.sub(r"<.*?>", "", x, flags=re.S)).strip() for x in re.findall(r"<td.*?>(.*?)</td>", tr, re.S)]
            if len(td) >= 3 and td[0]:
                sym = td[0].replace(".", "-")
                CAP.setdefault(sym, cap)
                out.append((sym, td[1], SECT.get(td[2], "أخرى"), "us"))
        return out
    except Exception:
        return []


def us_all():
    """S&P 500 (كبيرة) + S&P 400 (متوسطة) + S&P 600 (صغيرة). للتخفيف: متغير US_TIERS في Render مثل LM"""
    tiers, out, seen = os.environ.get("US_TIERS", "LMS"), [], set()
    for slug, cap in (("S%26P_500", "L"), ("S%26P_400", "M"), ("S%26P_600", "S")):
        if cap in tiers:
            for r in wiki(slug, cap):
                if r[0] not in seen:
                    seen.add(r[0])
                    out.append(r)
    return out


_sp = []


def universe(m):
    if m == "sa":
        return load_symbols("sa") + disc
    base = load_symbols("us")
    if not _sp:
        _sp.extend(us_all())
    ar = {r[0]: r for r in base}
    rows = [(r[0], ar[r[0]][1] if r[0] in ar else r[1], r[2], "us") for r in _sp]
    have = {r[0] for r in rows}
    return rows + [r for r in base if r[0] not in have] + [e for e in list(extras.values()) if e[0] not in have]


store = {"sa": {}, "us": {}}
info = {m: {"done": 0, "total": 0, "idx": None, "upd": ""} for m in store}


def cycle(m):
    if m == "us":
        movers()
    rows, st = universe(m), info[m]
    st["total"], st["done"] = len(rows), 0
    for sym in (("^TASI.SR", "TASI.SR", "^TASI") if m == "sa" else ("^GSPC",)):
        try:
            st["idx"] = index(sym)
            break
        except Exception:
            pass
    for i in range(0, len(rows), 48):
        with ThreadPoolExecutor(12) as ex:
            for s in ex.map(analyze, rows[i:i + 48]):
                if s:
                    store[m][s["sym"]] = s
        st["done"] = min(i + 48, len(rows))
        st["upd"] = time.strftime("%H:%M:%S", time.gmtime(time.time() + 10800))


from urllib.parse import urlencode

TG_T, TG_C = os.environ.get("TG_TOKEN"), os.environ.get("TG_CHAT")
TG_W = {x.strip() for x in os.environ.get("TG_WATCH", "").split(",") if x.strip()}
sent, first = set(), {"sa": True, "us": True}


def tg(text):
    if not (TG_T and TG_C):
        return
    try:
        data = urlencode({"chat_id": TG_C, "text": text}).encode()
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{TG_T}/sendMessage", data=data), timeout=15)
    except Exception:
        pass


def alerts_tg(m):
    """يرسل لتلقرام التنبيهات القوية (وزن 3+) وأي تنبيه على أسهم TG_WATCH، مرة وحدة باليوم لكل نموذج."""
    day, lines = time.strftime("%Y%m%d", time.gmtime(time.time() + 10800)), []
    for s in list(store[m].values()):
        for p in s["pats"]:
            if p[1] == 0 or p[2] == "trend" or (abs(p[3]) < 3 and s["sym"] not in TG_W):
                continue
            k = (day, s["sym"], p[0])
            if k in sent:
                continue
            sent.add(k)
            lines.append(f"{'🟢' if p[1] > 0 else '🔴'} {'🇸🇦' if m == 'sa' else '🇺🇸'} {s['name']} ({s['sym']})\n{p[0]} | {s['chg']:+.2f}% | سيولة {s['vr']}x")
    if not first[m] and lines:
        tg("\n\n".join(lines[:8]))
    first[m] = False


def worker(m, every):
    did = False
    while True:
        try:
            cycle(m)
            alerts_tg(m)
            if m == "us":
                float_fill()
            if m == "sa" and not did:
                did = True
                discover()
        except Exception:
            pass
        time.sleep(every)


def snapshot(m):
    m = "us" if m == "us" else "sa"
    st, S = info[m], list(store[m].values())
    sec = {}
    for s in S:
        sec.setdefault(s["sector"], []).append(s["chg"])
    sectors = sorted(({"name": k, "chg": round(avg(v), 2), "n": len(v)} for k, v in sec.items()), key=lambda x: -x["chg"])
    return {"m": m, "updated": st["upd"], "done": st["done"], "total": st["total"], "partial": st["done"] < st["total"],
            "stocks": [{**{k: v for k, v in s.items() if k not in ("closes", "ts")}, "fl": (FLT.get(s["sym"]) or {}).get("f"), "so": (FLT.get(s["sym"]) or {}).get("s")} for s in S],
            "sectors": sectors, "index": st["idx"] or proxy(S)}


def detail(sym):
    res = fetch(sym, "1y")
    meta, s = res["meta"], series(res)
    T, O, H, L, C, V = [list(x) for x in zip(*s)]
    P, r, vr, s20, s50 = pats(O, H, L, C, V)
    score, price = sum(x[3] for x in P), C[-1]
    pv = (H[-1] + L[-1] + C[-1]) / 3
    tr = [max(H[i] - L[i], abs(H[i] - C[i - 1]), abs(L[i] - C[i - 1])) for i in range(len(C) - 14, len(C))]
    why = [f"السعر {'فوق' if price > s20 else 'تحت'} متوسط 20 يوم ({s20:.2f})",
           f"RSI = {r:.0f} " + ("(تشبّع شراء)" if r > 70 else "(تشبّع بيع)" if r < 30 else "(منطقة محايدة)"),
           f"حجم اليوم {vr:.1f}x من المتوسط"]
    if s50:
        why.append(f"متوسط 20 يوم {'فوق' if s20 > s50 else 'تحت'} متوسط 50 يوم")
    return {"sym": sym, "name": meta.get("longName") or meta.get("shortName") or sym, "cur": meta.get("currency", ""),
            "exch": meta.get("fullExchangeName", ""), "price": round(price, 2), "prev": round(C[-2], 2),
            "chg": round((price / C[-2] - 1) * 100, 2), "hi": meta.get("regularMarketDayHigh"),
            "lo": meta.get("regularMarketDayLow"), "hi52": meta.get("fiftyTwoWeekHigh"), "lo52": meta.get("fiftyTwoWeekLow"),
            "vol": V[-1], "avgvol": round(avg(V[-21:-1])), "value": round(price * V[-1]), "rsi": round(r, 1),
            "sma20": round(s20, 2), "sma50": round(s50, 2) if s50 else None, "signal": sig(score), "score": score,
            "pats": P, "why": why, "atr": round(avg(tr), 2),
            "lv": {"p": round(pv, 2), "r1": round(2 * pv - L[-1], 2), "s1": round(2 * pv - H[-1], 2),
                   "r2": round(pv + H[-1] - L[-1], 2), "s2": round(pv - H[-1] + L[-1], 2),
                   "h20": round(max(H[-20:]), 2), "l20": round(min(L[-20:]), 2)},
            "vals": [round(x, 2) for x in C], "dates": [label(x[0]) for x in s],
            "o": [round(x, 2) for x in O], "h": [round(x, 2) for x in H], "l": [round(x, 2) for x in L], "v": V}


# ---------- القوائم المالية (تحتاج cookie + crumb من ياهو، وقد تفشل أحياناً) ----------
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_op.addheaders = [("User-Agent", UA["User-Agent"])]
_crumb = []
_fc = {}


def fund(sym):
    if sym in _fc and time.time() - _fc[sym][0] < 3600:
        return _fc[sym][1]
    if not _crumb:
        try:
            _op.open("https://fc.yahoo.com", timeout=10)
        except Exception:
            pass
        _crumb.append(_op.open("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=10).read().decode())
    mods = "summaryDetail,defaultKeyStatistics,financialData,incomeStatementHistory"
    url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{quote(sym)}?modules={mods}&crumb={quote(_crumb[0])}"
    d = json.load(_op.open(url, timeout=15))["quoteSummary"]["result"][0]
    g = lambda mod, k: ((d.get(mod) or {}).get(k) or {}).get("raw") if isinstance((d.get(mod) or {}).get(k), dict) else None
    inc = []
    for x in ((d.get("incomeStatementHistory") or {}).get("incomeStatementHistory") or [])[:4]:
        inc.append({"y": time.gmtime(x["endDate"]["raw"]).tm_year, "rev": (x.get("totalRevenue") or {}).get("raw"),
                    "ni": (x.get("netIncome") or {}).get("raw")})
    out = {"mcap": g("summaryDetail", "marketCap"), "pe": g("summaryDetail", "trailingPE"), "fpe": g("summaryDetail", "forwardPE"),
           "dy": g("summaryDetail", "dividendYield"), "beta": g("summaryDetail", "beta"),
           "pb": g("defaultKeyStatistics", "priceToBook"), "eps": g("defaultKeyStatistics", "trailingEps"),
           "roe": g("financialData", "returnOnEquity"), "roa": g("financialData", "returnOnAssets"),
           "pm": g("financialData", "profitMargins"), "gm": g("financialData", "grossMargins"),
           "rev": g("financialData", "totalRevenue"), "rg": g("financialData", "revenueGrowth"),
           "de": g("financialData", "debtToEquity"), "cr": g("financialData", "currentRatio"),
           "fcf": g("financialData", "freeCashflow"), "inc": inc}
    _fc[sym] = (time.time(), out)
    return out


FLT, extras = {}, {}


def crumb_():
    if not _crumb:
        try:
            _op.open("https://fc.yahoo.com", timeout=10)
        except Exception:
            pass
        _crumb.append(_op.open("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=10).read().decode())
    return _crumb[0]


def movers():
    """يوسّع قائمة الأمريكي بأسهم الحركة اليومية (رابحة، صغيرة، نشطة) من فاحصات ياهو الجاهزة."""
    for scr in ("day_gainers", "small_cap_gainers", "most_actives", "aggressive_small_caps"):
        try:
            u = f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?count=100&scrIds={scr}&crumb={quote(crumb_())}"
            for q in json.load(_op.open(u, timeout=15))["finance"]["result"][0].get("quotes", []):
                s = q.get("symbol", "")
                if s and s.isascii() and "." not in s and len(extras) < 400:
                    extras.setdefault(s, (s, q.get("shortName") or s, "أخرى", "us"))
                    CAP.setdefault(s, "X")
        except Exception:
            pass


def float_one(sym):
    try:
        u = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{quote(sym)}?modules=defaultKeyStatistics&crumb={quote(crumb_())}"
        k = json.load(_op.open(u, timeout=15))["quoteSummary"]["result"][0]["defaultKeyStatistics"]
        g = lambda n: k[n].get("raw") if isinstance(k.get(n), dict) else None
        FLT[sym] = {"f": g("floatShares"), "s": g("sharesOutstanding"), "t": time.time()}
    except Exception:
        FLT[sym] = {"f": None, "s": None, "t": time.time()}


def float_fill():
    """يجلب الفلوت للأسهم الأكثر حركة أولاً (300 سهم كل دورة، ويتجدد كل 24 ساعة)."""
    now = time.time()
    todo = [x for x in list(store["us"]) if x not in FLT or now - FLT[x]["t"] > (86400 if FLT[x]["f"] else 21600)]
    todo = sorted(todo, key=lambda x: -abs(store["us"][x]["chg"]))[:300]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(float_one, todo))


def news(q):
    d = yget(f"https://query1.finance.yahoo.com/v1/search?q={quote(q)}&newsCount=10&quotesCount=0".replace("/v1/search", "/v1/finance/search"), 300)
    return [{"title": n.get("title", ""), "pub": n.get("publisher", ""), "link": n.get("link", ""),
             "t": n.get("providerPublishTime", 0)} for n in d.get("news", [])]


def search(q):
    d = yget(f"https://query1.finance.yahoo.com/v1/finance/search?q={quote(q)}&quotesCount=8&newsCount=0", 120)
    return [{"sym": x["symbol"], "name": x.get("shortname") or x.get("longname") or x["symbol"], "exch": x.get("exchDisp", "")}
            for x in d.get("quotes", []) if x.get("quoteType") in ("EQUITY", "ETF", "INDEX")]


def intraday(sym):
    r = yget(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym)}?range=1d&interval=5m", 5)["chart"]["result"][0]
    off, q = r["meta"].get("gmtoffset", 0), r["indicators"]["quote"][0]
    out = {"t": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    for i, t in enumerate(r.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        lt = time.gmtime(t + off)
        out["t"].append(f"{lt.tm_hour:02d}:{lt.tm_min:02d}")
        for k, kk in (("o", "open"), ("h", "high"), ("l", "low")):
            out[k].append(q[kk][i] if q[kk][i] is not None else c)
        out["c"].append(c)
        out["v"].append(q["volume"][i] or 0)
    return out


def live(sym):
    r = yget(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym)}?range=1d&interval=1m", 5)["chart"]["result"][0]
    mt = r["meta"]
    p, pc = mt["regularMarketPrice"], mt.get("chartPreviousClose") or mt.get("previousClose")
    t = time.gmtime(mt.get("regularMarketTime", time.time()) + 10800)
    return {"price": round(p, 2), "chg": round((p / pc - 1) * 100, 2) if pc else 0, "hi": mt.get("regularMarketDayHigh"),
            "lo": mt.get("regularMarketDayLow"), "vol": mt.get("regularMarketVolume"),
            "time": f"{t.tm_hour:02d}:{t.tm_min:02d}:{t.tm_sec:02d}"}


import struct, zlib

MANIFEST = {"name": "PrivateAnalytics - تحليلات الأسهم", "short_name": "الأسهم", "lang": "ar", "dir": "rtl",
            "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#0a1330", "theme_color": "#0a1330",
            "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
SW = """self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(clients.claim()));
self.addEventListener('fetch',e=>{if(e.request.mode=='navigate'){e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open('v1').then(x=>x.put('/',c));return r}).catch(()=>caches.match('/')))}});"""
_ic = {}


def icon(n):
    if n in _ic:
        return _ic[n]
    bg, gold = (10, 19, 48), (217, 180, 106)
    bars = [(.22, .56, .34, .76), (.38, .44, .50, .76), (.54, .32, .66, .76), (.70, .20, .82, .76)]
    rows = []
    for y in range(n):
        fy, row = y / n, bytearray([0])
        for x in range(n):
            fx = x / n
            row += bytes(gold if any(a <= fx <= c and b <= fy <= d for a, b, c, d in bars) else bg)
        rows.append(bytes(row))

    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    _ic[n] = b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(b"".join(rows), 6)) + ch(b"IEND", b"")
    return _ic[n]


def static(p):
    if p == "/manifest.json":
        return json.dumps(MANIFEST, ensure_ascii=False).encode(), "application/manifest+json; charset=utf-8"
    if p == "/sw.js":
        return SW.encode(), "application/javascript; charset=utf-8"
    if p in ("/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"):
        return icon({"/icon-192.png": 192, "/icon-512.png": 512}.get(p, 180)), "image/png"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        code, ct = 200, "application/json; charset=utf-8"
        try:
            sp = static(u.path)
            if sp:
                out = sp
            elif u.path == "/api/market":
                out = snapshot(q.get("m", "sa"))
            elif u.path == "/api/stock":
                out = detail(q["sym"])
            elif u.path == "/api/fund":
                out = fund(q["sym"])
            elif u.path == "/api/news":
                out = news(q.get("sym") or q.get("q", ""))
            elif u.path == "/api/intraday":
                out = intraday(q["sym"])
            elif u.path == "/api/quote":
                out = live(q["sym"])
            elif u.path == "/health":
                out = "ok"
            elif u.path == "/api/search":
                out = search(q.get("q", ""))
            else:
                out, ct = None, "text/html; charset=utf-8"
            if isinstance(out, tuple):
                body, ct = out
            else:
                body = open(os.path.join(HERE, "index.html"), "rb").read() if out is None else json.dumps(out, ensure_ascii=False).encode()
        except Exception as e:
            code, body = 500, json.dumps({"error": str(e)}).encode()
        gz = len(body) > 1000 and "gzip" in self.headers.get("Accept-Encoding", "")
        if gz:
            body = gzip.compress(body, 5)
        self.send_response(code)
        self.send_header("Content-Type", ct)
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    for m, ev in (("sa", 40), ("us", 240)):
        threading.Thread(target=worker, args=(m, ev), daemon=True).start()
    tg("✅ منصة PrivateAnalytics شغّالة وبتوصلك التنبيهات القوية هنا")
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    print(f"الخادم شغّال على المنفذ {port}")
    ThreadingHTTPServer((host, port), H).serve_forever()
