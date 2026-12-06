"""All NSE-listed equities. Downloads NSE's official EQUITY_L.csv (cached 7 days in data/).
If the download is blocked, save that file manually to backend/data/equity_l.csv."""
import os, csv, io, time, urllib.request
URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
FILE = os.path.join(os.getenv("DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"), "equity_l.csv")
INDICES = {"^NSEI": "NIFTY 50", "^NSEBANK": "Bank Nifty"}
POPULAR = ["^NSEI", "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "ITC", "BHARTIARTL", "LT", "TATAMOTORS", "SUNPHARMA"]
FALLBACK = """RELIANCE:Reliance Industries,TCS:Tata Consultancy Services,HDFCBANK:HDFC Bank,INFY:Infosys,ICICIBANK:ICICI Bank,SBIN:State Bank of India,ITC:ITC,BHARTIARTL:Bharti Airtel,LT:Larsen & Toubro,TATAMOTORS:Tata Motors,SUNPHARMA:Sun Pharmaceutical,ADANIENT:Adani Enterprises,ADANIPORTS:Adani Ports,AXISBANK:Axis Bank,KOTAKBANK:Kotak Mahindra Bank,HINDUNILVR:Hindustan Unilever,BAJFINANCE:Bajaj Finance,MARUTI:Maruti Suzuki,M&M:Mahindra & Mahindra,WIPRO:Wipro,HCLTECH:HCL Technologies,ASIANPAINT:Asian Paints,TITAN:Titan Company,NTPC:NTPC,POWERGRID:Power Grid,ONGC:Oil & Natural Gas Corp,COALINDIA:Coal India,TATASTEEL:Tata Steel,JSWSTEEL:JSW Steel,ULTRACEMCO:UltraTech Cement,NESTLEIND:Nestle India,TECHM:Tech Mahindra,ZOMATO:Zomato,DMART:Avenue Supermarts,IRCTC:IRCTC,HAL:Hindustan Aeronautics,BEL:Bharat Electronics,VEDL:Vedanta,YESBANK:Yes Bank,IDEA:Vodafone Idea,PAYTM:One 97 Communications,BAJAJ-AUTO:Bajaj Auto,EICHERMOT:Eicher Motors,DRREDDY:Dr Reddys Laboratories,CIPLA:Cipla,DIVISLAB:Divis Laboratories,HINDALCO:Hindalco,GRASIM:Grasim,BPCL:Bharat Petroleum"""

_rows, _by = [], {}

def _parse(text):
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if r.get("SERIES", "EQ") in ("EQ", "BE", "SM", "ST") and r.get("SYMBOL"):
            out.append((r["SYMBOL"], r.get("NAME OF COMPANY", r["SYMBOL"])))
    return out

def load():
    global _rows, _by
    items = []
    try:
        stale = os.path.exists(FILE) and time.time() - os.path.getmtime(FILE) > 7 * 86400 and not os.getenv("NO_REFRESH")
        if not os.path.exists(FILE) or stale:
            try:
                req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"})
                data = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore")
                if len(data) > 10000:
                    os.makedirs(os.path.dirname(FILE), exist_ok=True)
                    open(FILE, "w", encoding="utf-8").write(data)
            except Exception as e:
                print("NSE download failed:", e)
        if os.path.exists(FILE):
            items = _parse(open(FILE, encoding="utf-8").read())
    except Exception as e:
        print("NSE list unavailable, using built-in list:", e)
    if len(items) < 100:
        items = [tuple(x.split(":", 1)) for x in FALLBACK.split(",")]
    rows = [(k, v) for k, v in INDICES.items()] + [(s + ".NS", n) for s, n in items]
    _rows = [(sym, name, sym.replace(".NS", "").lower(), name.lower()) for sym, name in rows]
    _by = {r[0]: r[1] for r in _rows}
    print(f"Loaded {len(_rows)} instruments")

def known(sym): return sym in _by
def name(sym): return _by.get(sym, sym)

def search(q, limit=8):
    q = q.strip().lower()
    if not q:
        return [{"symbol": s, "name": _by[s]} for s in (p if p.startswith("^") else p + ".NS" for p in POPULAR) if s in _by]
    scored = []
    for sym, nm, sl, nl in _rows:
        if sl == q: sc = 0
        elif sl.startswith(q): sc = 1
        elif nl.startswith(q): sc = 2
        elif any(w.startswith(q) for w in nl.split()): sc = 3
        elif q in sl or q in nl: sc = 4
        else: continue
        scored.append((sc, len(sl), sym, nm))
    scored.sort()
    return [{"symbol": s, "name": n} for _, _, s, n in scored[:limit]]

load()
