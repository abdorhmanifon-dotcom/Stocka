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
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    return [(t, c, v or 0) for t, c, v in zip(ts, q["close"], q["volume"]) if c is not None]


def label(t):
    lt = time.gmtime(t)
    return f"{lt.tm_mday} {MONTHS[lt.tm_mon - 1]}"


avg = lambda a: sum(a) / len(a) if a else 0


def rsi(c, n=14):
    d = [c[i] - c[i - 1] for i in range(len(c) - n, len(c))]
    g = sum(x for x in d if x > 0) / n
    l = -sum(x for x in d if x < 0) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def signal(price, sma, r):
    if price > sma and 50 <= r < 70:
        return "شراء"
    if price < sma and r < 50:
        return "بيع"
    return "محايد"


def analyze(row):
    code, name, sector, m = row
    sym = code + ".SR" if m == "sa" else code
    try:
        res = fetch(sym, "3mo")
        s = series(res)
        if len(s) < 22:
            return None, []
        c, v = [x[1] for x in s], [x[2] for x in s]
        price, prev, r = c[-1], c[-2], rsi(c)
        name = name or res["meta"].get("shortName") or code
        al, av = [], avg(v[-21:-1])
        if av and v[-1] > 2 * av:
            al.append({"score": v[-1] / av, "text": f"ارتفاع غير طبيعي في حجم التداول على {name}", "sym": sym})
        if price > max(c[-21:-1]):
            al.append({"score": 2, "text": f"اختراق أعلى سعر في 20 يوم لسهم {name}", "sym": sym})
        elif price < min(c[-21:-1]):
            al.append({"score": 2, "text": f"كسر أدنى سعر في 20 يوم لسهم {name}", "sym": sym})
        meta = res["meta"]
        return {"sym": sym, "code": code, "name": name, "sector": sector, "price": round(price, 2),
                "chg": round((price / prev - 1) * 100, 2), "vol": v[-1], "value": round(price * v[-1]),
                "rsi": round(r, 1), "signal": signal(price, avg(c[-20:]), r),
                "hi": meta.get("regularMarketDayHigh"), "lo": meta.get("regularMarketDayLow"),
                "closes": c[-30:], "ts": [x[0] for x in s][-30:]}, al
    except Exception:
        return None, []


def index(sym):
    s = series(fetch(sym, "2mo"))[-30:]
    c = [x[1] for x in s]
    return {"price": round(c[-1], 2), "chg": round((c[-1] / c[-2] - 1) * 100, 2),
            "vals": [round(x, 2) for x in c], "dates": [label(x[0]) for x in s]}


def proxy(stocks):
    full = [x for x in stocks if len(x.get("closes", [])) >= 30]
    if not full:
        return None
    vals = [avg([x["closes"][i] / x["closes"][0] for x in full]) * 100 for i in range(30)]
    return {"price": round(vals[-1], 2), "chg": round((vals[-1] / vals[-2] - 1) * 100, 2),
            "vals": [round(v, 2) for v in vals], "dates": [label(t) for t in full[0]["ts"]], "approx": True}


def build(m):
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(analyze, load_symbols(m)))
    stocks = [r for r, _ in res if r]
    alerts = sorted([a for _, al in res for a in al], key=lambda a: -a["score"])[:6]
    sec = {}
    for s in stocks:
        sec.setdefault(s["sector"], []).append(s["chg"])
    sectors = sorted(({"name": k, "chg": round(avg(v), 2), "n": len(v)} for k, v in sec.items()), key=lambda x: -x["chg"])
    idx = None
    for sym in (("^TASI.SR", "TASI.SR", "^TASI") if m == "sa" else ("^GSPC",)):
        try:
            idx = index(sym)
            break
        except Exception:
            pass
    idx = idx or proxy(stocks)
    for s in stocks:
        s.pop("closes", None)
        s.pop("ts", None)
    return {"m": m, "updated": time.strftime("%H:%M:%S", time.gmtime(time.time() + 10800)),
            "stocks": stocks, "sectors": sectors, "alerts": alerts, "index": idx}


mc, lock = {}, threading.Lock()


def get_market(m):
    m = "us" if m == "us" else "sa"
    with lock:
        if m not in mc or time.time() - mc[m][0] > TTL:
            mc[m] = (time.time(), build(m))
        return mc[m][1]


def detail(sym):
    res = fetch(sym, "1y")
    meta, s = res["meta"], series(res)
    c, v = [x[1] for x in s], [x[2] for x in s]
    price, r = c[-1], rsi(c)
    sma20, sma50 = avg(c[-20:]), (avg(c[-50:]) if len(c) >= 50 else None)
    av = avg(v[-21:-1])
    why = [f"السعر {'فوق' if price > sma20 else 'تحت'} متوسط 20 يوم ({sma20:.2f})",
           f"RSI = {r:.0f} " + ("(تشبّع شراء)" if r > 70 else "(تشبّع بيع)" if r < 30 else "(منطقة محايدة)")]
    if sma50:
        why.append(f"متوسط 20 يوم {'فوق' if sma20 > sma50 else 'تحت'} متوسط 50 يوم")
    if av:
        why.append(f"حجم اليوم {v[-1] / av:.1f}x من المتوسط")
    return {"sym": sym, "name": meta.get("longName") or meta.get("shortName") or sym, "cur": meta.get("currency", ""),
            "exch": meta.get("fullExchangeName", ""), "price": round(price, 2), "prev": round(c[-2], 2),
            "chg": round((price / c[-2] - 1) * 100, 2), "hi": meta.get("regularMarketDayHigh"),
            "lo": meta.get("regularMarketDayLow"), "hi52": meta.get("fiftyTwoWeekHigh"), "lo52": meta.get("fiftyTwoWeekLow"),
            "vol": v[-1], "avgvol": round(av), "value": round(price * v[-1]), "rsi": round(r, 1),
            "sma20": round(sma20, 2), "sma50": round(sma50, 2) if sma50 else None, "signal": signal(price, sma20, r),
            "why": why, "vals": [round(x, 2) for x in c], "dates": [label(x[0]) for x in s]}


def news(q):
    d = yget(f"https://query1.finance.yahoo.com/v1/finance/search?q={quote(q)}&newsCount=10&quotesCount=0", 300)
    return [{"title": n.get("title", ""), "pub": n.get("publisher", ""), "link": n.get("link", ""),
             "t": n.get("providerPublishTime", 0)} for n in d.get("news", [])]


def search(q):
    d = yget(f"https://query1.finance.yahoo.com/v1/finance/search?q={quote(q)}&quotesCount=8&newsCount=0", 120)
    return [{"sym": x["symbol"], "name": x.get("shortname") or x.get("longname") or x["symbol"], "exch": x.get("exchDisp", "")}
            for x in d.get("quotes", []) if x.get("quoteType") in ("EQUITY", "ETF", "INDEX")]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        code, ct = 200, "application/json; charset=utf-8"
        try:
            if u.path == "/api/market":
                out = get_market(q.get("m", "sa"))
            elif u.path == "/api/stock":
                out = detail(q["sym"])
            elif u.path == "/api/news":
                out = news(q.get("sym") or q.get("q", ""))
            elif u.path == "/api/search":
                out = search(q.get("q", ""))
            else:
                out, ct = None, "text/html; charset=utf-8"
            body = open(os.path.join(HERE, "index.html"), "rb").read() if out is None else json.dumps(out, ensure_ascii=False).encode()
        except Exception as e:
            code, body = 500, json.dumps({"error": str(e)}).encode()
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    print(f"الخادم شغّال على المنفذ {port}")
    ThreadingHTTPServer((host, port), H).serve_forever()
