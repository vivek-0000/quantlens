"""Numpy-only LSTM inference: the server needs no TensorFlow or PyTorch.
train.py (run on your PC) writes the weights into backend/saved/."""
import os, json, glob, numpy as np, pandas as pd
from features import load, indicators, feature_matrix, FEATS

WIN = 60
DIR = os.path.join(os.getenv("DATA_DIR") or os.path.dirname(os.path.abspath(__file__)), "saved")
os.makedirs(DIR, exist_ok=True)
_W = {}

def key(sym):
    return sym.replace("^", "").replace("&", "and")

def prep(df):
    d = indicators(df).dropna()
    F = feature_matrix(d).replace([np.inf, -np.inf], np.nan).fillna(0).clip(-50, 50)
    return d, F.values.astype("float32")

def _index():
    out = {}
    for f in glob.glob(os.path.join(DIR, "*.json")):
        try:
            m = json.load(open(f)); out[m["symbol"]] = m
        except Exception:
            pass
    return out

_idx = _index()

def reload_index():
    global _idx
    _idx = _index()

def trained_symbols():
    return sorted(_idx, key=lambda s: (not s.startswith("^"), s))

def is_ready(sym):
    return sym in _idx and all(os.path.exists(os.path.join(DIR, f"{key(sym)}_{k}.npz")) for k in ("tf", "pt"))

def _weights(sym, kind):
    k = (sym, kind)
    if k not in _W:
        z = np.load(os.path.join(DIR, f"{key(sym)}_{kind}.npz"))
        _W[k] = {n: z[n].astype("float64") for n in z.files}
    return _W[k]

def _sig(x):
    return 1 / (1 + np.exp(-x))

def lstm(x, W, U, b):
    """One LSTM layer. Gate order i, f, g, o (identical in Keras and PyTorch)."""
    H = U.shape[0]
    h, c, out = np.zeros(H), np.zeros(H), []
    z0 = x @ W + b
    for t in range(len(x)):
        z = z0[t] + h @ U
        c = _sig(z[H:2 * H]) * c + _sig(z[:H]) * np.tanh(z[2 * H:3 * H])
        h = _sig(z[3 * H:]) * np.tanh(c)
        out.append(h)
    return np.array(out)

def run(w, x):
    h = x
    for i in range(len([k for k in w if k[0] == "W" and k[1:].isdigit()])):
        h = lstm(h, w[f"W{i}"], w[f"U{i}"], w[f"b{i}"])
    return float((h[-1] @ w["Wo"] + w["bo"])[0])

def forecast(sym, kind, H):
    if not is_ready(sym):
        raise ValueError(f"No trained model for {sym}. Run train.py on your PC.")
    meta, w = _idx[sym], _weights(sym, kind)
    mu, sd = np.array(meta["mu"]), np.array(meta["sd"])
    df = load(sym)
    d0, _ = prep(df)
    atr0 = float(d0.atr.iloc[-1])
    dates = pd.bdate_range(df.index[-1] + pd.Timedelta(days=1), periods=H)
    df, out = df.tail(150), []
    for t, dt in enumerate(dates, 1):
        _, F = prep(df)
        r = float(np.clip(run(w, (F[-WIN:] - mu) / sd), -5, 5))
        last = float(df.Close.iloc[-1]); c = last * float(np.exp(r / 100))
        b1 = atr0 * t ** .5
        out.append({"date": dt.strftime("%Y-%m-%d"), "price": c, "lo1": c - b1, "hi1": c + b1,
                    "lo2": c - 2 * b1, "hi2": c + 2 * b1})
        row = pd.DataFrame({"Open": [last], "High": [max(c, last) + .25 * atr0], "Low": [min(c, last) - .25 * atr0],
                            "Close": [c], "Volume": [df.Volume.tail(20).mean()]}, index=[dt])
        df = pd.concat([df, row]).tail(150)
    return out, {**meta[kind], "test_days": meta["test_days"], "trained_on": meta["trained_on"]}
