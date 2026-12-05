"""Dual LSTM forecasters (TensorFlow + PyTorch). Each predicts next-day log return
from a 60-day window of [return, RSI, MACD, MACD hist, %B, ATR%, volume change]."""
import os, json, threading, numpy as np, pandas as pd
from features import load, indicators, feature_matrix, FEATS

WIN = 60
DIR = os.path.join(os.getenv("DATA_DIR") or os.path.dirname(os.path.abspath(__file__)), "saved")
os.makedirs(DIR, exist_ok=True)
_mem, _locks, _jobs = {}, {}, {}
_train_sem, _jl = threading.Semaphore(1), threading.Lock()

def _prep(df):
    d = indicators(df).dropna()
    F = feature_matrix(d).replace([np.inf, -np.inf], np.nan).fillna(0).clip(-50, 50)
    return d, F.values.astype("float32")

def _tf_model():
    import tensorflow as tf
    L = tf.keras.layers
    m = tf.keras.Sequential([L.Input((WIN, len(FEATS))), L.LSTM(64, return_sequences=True),
                             L.Dropout(.2), L.LSTM(32), L.Dense(1)])
    m.compile("adam", "huber")
    return m

def _torch_model():
    import torch.nn as nn
    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.l = nn.LSTM(len(FEATS), 64, 2, batch_first=True, dropout=.2)
            s.o = nn.Linear(64, 1)
        def forward(s, x):
            h, _ = s.l(x)
            return s.o(h[:, -1]).squeeze(-1)
    return Net()

def _paths(sym, kind):
    base = os.path.join(DIR, f"{sym.replace('^', '')}_{kind}")
    return base + (".keras" if kind == "tf" else ".pt"), base + ".json"

def _train(sym, kind):
    d, F = _prep(load(sym))
    mu, sd = F.mean(0), F.std(0) + 1e-6
    Z = (F - mu) / sd
    idx = np.arange(WIN - 1, len(F) - 1)
    X = np.stack([Z[i - WIN + 1:i + 1] for i in idx]).astype("float32")
    y = F[idx + 1, 0].astype("float32")          # next-day log return (%)
    cut = int(len(X) * .85)                       # chronological split, no shuffling
    wp, mp = _paths(sym, kind)
    if kind == "tf":
        import tensorflow as tf
        m = _tf_model()
        m.fit(X[:cut], y[:cut], epochs=30, batch_size=64, validation_split=.1, verbose=0,
              callbacks=[tf.keras.callbacks.EarlyStopping(patience=5, restore_best_weights=True)])
        pred = m.predict(X[cut:], verbose=0).ravel()
        m.save(wp)
    else:
        import torch, torch.nn as nn
        torch.manual_seed(7)
        m = _torch_model()
        opt, lf = torch.optim.Adam(m.parameters(), 1e-3), nn.HuberLoss()
        Xt, yt = torch.tensor(X[:cut]), torch.tensor(y[:cut])
        for _ in range(20):
            m.train()
            perm = torch.randperm(len(Xt))
            for b in range(0, len(perm), 64):
                j = perm[b:b + 64]
                opt.zero_grad(); lf(m(Xt[j]), yt[j]).backward(); opt.step()
        m.eval()
        with torch.no_grad():
            pred = m(torch.tensor(X[cut:])).numpy()
        torch.save(m.state_dict(), wp)
    close = d.Close.values
    prev, actual = close[idx[cut:]], close[idx[cut:] + 1]
    pc = prev * np.exp(pred / 100)
    meta = {"mu": mu.tolist(), "sd": sd.tolist(),
            "mape": float(np.mean(np.abs((actual - pc) / actual)) * 100),
            "r2": float(1 - ((actual - pc) ** 2).sum() / ((actual - actual.mean()) ** 2).sum()),
            "test_days": int(len(pred)), "trained_on": str(d.index[-1].date())}
    json.dump(meta, open(mp, "w"))
    return m, meta

def _get(sym, kind):
    key = (sym, kind)
    with _locks.setdefault(key, threading.Lock()):
        if key in _mem:
            return _mem[key]
        wp, mp = _paths(sym, kind)
        if os.path.exists(wp) and os.path.exists(mp):
            meta = json.load(open(mp))
            if kind == "tf":
                import tensorflow as tf
                m = tf.keras.models.load_model(wp)
            else:
                import torch
                m = _torch_model(); m.load_state_dict(torch.load(wp)); m.eval()
        else:
            with _train_sem:                      # one training run at a time keeps RAM low
                m, meta = _train(sym, kind)
        _mem[key] = (m, meta)
        return m, meta

def _step(m, kind, Z):
    x = Z[None].astype("float32")
    if kind == "tf":
        return float(m(x, training=False).numpy()[0, 0])
    import torch
    with torch.no_grad():
        return float(m(torch.tensor(x)).item())

def forecast(sym, kind, H):
    m, meta = _get(sym, kind)
    df = load(sym)
    mu, sd = np.array(meta["mu"]), np.array(meta["sd"])
    d0, _ = _prep(df.tail(400))
    atr0 = float(d0.atr.iloc[-1])
    dates = pd.bdate_range(df.index[-1] + pd.Timedelta(days=1), periods=H)
    out = []
    for t, dt in enumerate(dates, 1):
        d, F = _prep(df.tail(400))
        r = float(np.clip(_step(m, kind, (F[-WIN:] - mu) / sd), -5, 5))
        last = float(df.Close.iloc[-1]); c = last * float(np.exp(r / 100))
        b1 = atr0 * t ** .5
        out.append({"date": dt.strftime("%Y-%m-%d"), "price": c, "lo1": c - b1, "hi1": c + b1,
                    "lo2": c - 2 * b1, "hi2": c + 2 * b1})
        row = pd.DataFrame({"Open": [last], "High": [max(c, last) + .25 * atr0], "Low": [min(c, last) - .25 * atr0],
                            "Close": [c], "Volume": [df.Volume.tail(20).mean()]}, index=[dt])
        df = pd.concat([df, row])
    return out, {k: meta[k] for k in ("mape", "r2", "test_days", "trained_on")}

def is_ready(sym):
    return all(os.path.exists(p) for k in ("tf", "pt") for p in _paths(sym, k))

def job(sym):
    return _jobs.get(sym)

def start_training(sym):
    """Train both models in a background thread so web requests never time out."""
    with _jl:
        j = _jobs.get(sym)
        if j and j["state"] == "running":
            return j
        j = _jobs[sym] = {"state": "running", "error": None}
    def run():
        try:
            for k in ("tf", "pt"):
                _get(sym, k)
            j["state"] = "done"
        except Exception as e:
            j["state"], j["error"] = "error", str(e)
    threading.Thread(target=run, daemon=True).start()
    return j
