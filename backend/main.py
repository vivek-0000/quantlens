import json, os, time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from features import load, indicators
import models, symbols

app = FastAPI(title="QuantLens API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
_cache = {}

@app.exception_handler(ValueError)
async def _value_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)

@app.exception_handler(Exception)
async def _any_error(request, exc):
    return JSONResponse({"detail": "Market data is temporarily unavailable. Please try again shortly."}, status_code=503)

def _rows(d, cols):
    x = d[cols].copy()
    x.insert(0, "date", x.index.strftime("%Y-%m-%d"))
    return json.loads(x.to_json(orient="records"))

def _ok(symbol):
    if not symbols.known(symbol):
        raise HTTPException(404, "Unknown symbol")

@app.get("/api/health")
def health():
    return {"ok": True, "trained": len(models.trained_symbols())}

@app.get("/api/search")
def search(q: str = ""):
    if q.strip():
        res = symbols.search(q)
    else:   # nothing typed: show the stocks that have AI forecasts
        res = [{"symbol": s, "name": symbols.name(s)} for s in models.trained_symbols()[:12]] or symbols.search("")
    for r in res:
        r["ai"] = models.is_ready(r["symbol"])
    return res

@app.get("/api/stocks")
def stocks():
    return search("")

@app.get("/api/history/{symbol}")
def history(symbol: str, days: int = 260):
    _ok(symbol)
    d = load(symbol).tail(days)
    return _rows(d.rename(columns={"Open": "o", "High": "h", "Low": "l", "Close": "c", "Volume": "v"}), ["o", "h", "l", "c", "v"])

@app.get("/api/indicators/{symbol}")
def inds(symbol: str, days: int = 260):
    _ok(symbol)
    d = indicators(load(symbol)).tail(days)
    return _rows(d, ["rsi", "macd", "signal", "hist", "bb_lo", "bb_mid", "bb_up", "atr"])

@app.get("/api/predict/{symbol}")
def predict(symbol: str, model: str = "tf", horizon: int = 30):
    _ok(symbol)
    if model not in ("tf", "pt"):
        raise HTTPException(400, "model must be tf or pt")
    try:
        pts, metrics = models.forecast(symbol, model, max(1, min(horizon, 60)))
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"model": model, "metrics": metrics, "points": pts}

@app.get("/api/compare/{symbol}")
def compare(symbol: str, horizon: int = 60):
    _ok(symbol)
    if not models.is_ready(symbol):
        return {"status": "unavailable"}
    h = max(1, min(horizon, 60))
    k = (symbol, str(load(symbol).index[-1].date()), h)
    hit = _cache.get(k)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    tf, mt = models.forecast(symbol, "tf", h)
    pt, mp = models.forecast(symbol, "pt", h)
    en = [{kk: (a[kk] + b[kk]) / 2 if kk != "date" else a[kk] for kk in a} for a, b in zip(tf, pt)]
    res = {"tf": {"points": tf, "metrics": mt}, "pt": {"points": pt, "metrics": mp}, "en": {"points": en}}
    if len(_cache) > 40:
        _cache.clear()
    _cache[k] = (time.time(), res)
    return res

# Serve the built React app from the same server (single URL)
DIST = os.getenv("FRONTEND_DIST") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
if os.path.isdir(DIST):
    DIST = os.path.abspath(DIST)
    if os.path.isdir(os.path.join(DIST, "assets")):
        app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = os.path.abspath(os.path.join(DIST, path))
        if path and f.startswith(DIST + os.sep) and os.path.isfile(f):
            return FileResponse(f)
        return FileResponse(os.path.join(DIST, "index.html"))
