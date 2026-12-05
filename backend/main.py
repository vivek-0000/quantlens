import json, os
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from features import load, indicators
import models, symbols

app = FastAPI(title="QuantLens API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

def _rows(d, cols):
    x = d[cols].copy()
    x.insert(0, "date", x.index.strftime("%Y-%m-%d"))
    return json.loads(x.to_json(orient="records"))

def _ok(symbol):
    if not symbols.known(symbol):
        raise HTTPException(404, "Unknown symbol")

@app.get("/api/search")
def search(q: str = ""):
    return symbols.search(q)

@app.get("/api/stocks")
def stocks():
    return symbols.search("")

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
    pts, metrics = models.forecast(symbol, model, max(1, min(horizon, 60)))
    return {"model": model, "metrics": metrics, "points": pts}

@app.get("/api/compare/{symbol}")
def compare(symbol: str, horizon: int = 60):
    _ok(symbol)
    h = max(1, min(horizon, 60))
    if not models.is_ready(symbol):
        j = models.job(symbol)
        if j and j["state"] == "error":
            models._jobs.pop(symbol, None)
            raise HTTPException(422, j["error"])
        models.start_training(symbol)
        return JSONResponse({"status": "training"}, status_code=202)
    try:
        with ThreadPoolExecutor(2) as ex:
            ft, fp = ex.submit(models.forecast, symbol, "tf", h), ex.submit(models.forecast, symbol, "pt", h)
            (tf, mt), (pt, mp) = ft.result(), fp.result()
    except ValueError as e:
        raise HTTPException(422, str(e))
    en = [{k: (a[k] + b[k]) / 2 if k != "date" else a[k] for k in a} for a, b in zip(tf, pt)]
    return {"tf": {"points": tf, "metrics": mt}, "pt": {"points": pt, "metrics": mp}, "en": {"points": en}}

@app.get("/api/health")
def health():
    return {"ok": True}

# Serve the built React app from the same server (single container / single URL)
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
