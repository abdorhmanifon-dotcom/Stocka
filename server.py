#!/usr/bin/env python3
"""PrivateAnalytics - لوحة تحليلات الأسهم. بدون أي مكتبات خارجية.
محلياً: python3 server.py ثم http://localhost:8000
على Render: Start Command = python server.py"""
import json, os, time, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
TTL = 60
MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]

# الرمز,الاسم,القطاع  (أضف أسهم جديدة في ملف symbols.txt بنفس الصيغة أو الرمز فقط)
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


def load_symbols():
    rows, seen = [], set()
    texts = [BUILTIN]
    p = os.path.join(HERE, "symbols.txt")
    if os.path.exists(p):
        texts.append(open(p, encoding="utf-8").read())
    for t in texts:
        for line in t.splitlines():
            parts = [x.strip() for x in line.split(",")]
            if not parts or not parts[0] or parts[0].startswith("#"):
                continue
            code = parts[0]
            if code in seen:
                continue
            seen.add(code)
            rows.append((code, parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else "أخرى"))
    return rows


def fetch(sym, rng):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["chart"]["result"][0]


def series(res):
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    return [(t, c, v or 0) for t, c, v in zip(ts, q["close"], q["volume"]) if c is not None]


def label(t):
    lt = time.gmtime(t)
    return f"{lt.tm_mday} {MONTHS[lt.tm_mon - 1]}"


def rsi(c, n=14):
    d = [c[i] - c[i - 1] for i in range(len(c) - n, len(c))]
    g = sum(x for x in d if x > 0) / n
    l = -sum(x for x in d if x < 0) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def analyze(row):
    code, name, sector = row
    try:
        res = fetch(code + ".SR", "3mo")
        s = series(res)
        if len(s) < 22:
            return None, []
        c = [x[1] for x in s]
        v = [x[2] for x in s]
        price, prev = c[-1], c[-2]
        chg = (price / prev - 1) * 100
        r = rsi(c)
        sma = sum(c[-20:]) / 20
        if price > sma and 50 <= r < 70:
            sig = "شراء"
        elif price < sma and r < 50:
            sig = "بيع"
        else:
            sig = "محايد"
        name = name or res["meta"].get("shortName") or code
        alerts = []
        avgv = sum(v[-21:-1]) / 20
        if avgv and v[-1] > 2 * avgv:
            alerts.append({"score": v[-1] / avgv, "text": f"ارتفاع غير طبيعي في حجم التداول على {name}"})
        if price > max(c[-21:-1]):
            alerts.append({"score": 2, "text": f"اختراق أعلى سعر في 20 يوم لسهم {name}"})
        elif price < min(c[-21:-1]):
            alerts.append({"score": 2, "text": f"كسر أدنى سعر في 20 يوم لسهم {name}"})
        stock = {"code": code, "name": name, "sector": sector, "price": round(price, 2),
                 "chg": round(chg, 2), "vol": v[-1], "rsi": round(r, 1), "signal": sig,
                 "closes": c[-30:], "ts": [x[0] for x in s][-30:]}
        return stock, alerts
    except Exception:
        return None, []


def index(sym):
    s = series(fetch(sym, "2mo"))[-30:]
    c = [x[1] for x in s]
    return {"price": round(c[-1], 2), "chg": round((c[-1] / c[-2] - 1) * 100, 2),
            "vals": [round(x, 2) for x in c], "dates": [label(x[0]) for x in s]}


def proxy(stocks):
    """مؤشر تقريبي (متوسط متساوي الأوزان) يُستخدم إذا تعذّر جلب تاسي من ياهو."""
    full = [x for x in stocks if len(x.get("closes", [])) >= 30]
    if not full:
        return None
    vals = [sum(x["closes"][i] / x["closes"][0] for x in full) / len(full) * 100 for i in range(30)]
    return {"price": round(vals[-1], 2), "chg": round((vals[-1] / vals[-2] - 1) * 100, 2),
            "vals": [round(v, 2) for v in vals], "dates": [label(t) for t in full[0]["ts"]],
            "approx": True}


def build():
    rows = load_symbols()
    with ThreadPoolExecutor(12) as ex:
        results = list(ex.map(analyze, rows))
    stocks = [r for r, _ in results if r]
    alerts = sorted([a for _, al in results for a in al], key=lambda a: -a["score"])[:6]
    sec = {}
    for s in stocks:
        sec.setdefault(s["sector"], []).append(s["chg"])
    sectors = sorted(({"name": k, "chg": round(sum(v) / len(v), 2)} for k, v in sec.items()),
                     key=lambda x: -x["chg"])

    tasi = None
    for sym in ("^TASI.SR", "TASI.SR", "^TASI"):
        try:
            tasi = index(sym)
            break
        except Exception:
            pass
    if not tasi:
        tasi = proxy(stocks)
    try:
        sp = index("^GSPC")
    except Exception:
        sp = None

    for st in stocks:
        st.pop("closes", None)
        st.pop("ts", None)
    return {"updated": time.strftime("%H:%M:%S", time.gmtime(time.time() + 10800)),
            "stocks": stocks, "sectors": sectors,
            "alerts": [{"text": a["text"]} for a in alerts],
            "charts": {"tasi": tasi, "sp": sp}}


cache = {"t": 0, "data": None}
lock = threading.Lock()


def get_data():
    with lock:
        if cache["data"] is None or time.time() - cache["t"] > TTL:
            cache["data"], cache["t"] = build(), time.time()
        return cache["data"]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/api/data"):
            try:
                body, code, ct = json.dumps(get_data(), ensure_ascii=False).encode(), 200, "application/json; charset=utf-8"
            except Exception as e:
                body, code, ct = json.dumps({"error": str(e)}).encode(), 500, "application/json"
        else:
            body, code, ct = open(os.path.join(HERE, "index.html"), "rb").read(), 200, "text/html; charset=utf-8"
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    print(f"الخادم شغّال على المنفذ {port}")
    ThreadingHTTPServer((host, port), H).serve_forever()
