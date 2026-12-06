"""Train the TensorFlow + PyTorch LSTMs on YOUR PC and export tiny numpy weight files
(backend/saved/*.npz + *.json) that the free-tier server runs without TensorFlow/PyTorch.

    pip install -r requirements-train.txt
    python train.py                    # NIFTY 50 + NIFTY index + Bank Nifty
    python train.py TCS INFY ITC       # only these stocks (NSE codes)
    python train.py --force            # retrain stocks that already have models
"""
import os, sys, json, time
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
import numpy as np
from features import load
from models import WIN, DIR, key, prep, run
from features import FEATS

NIFTY50 = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV BPCL BHARTIARTL BRITANNIA CIPLA
COALINDIA DIVISLAB DRREDDY EICHERMOT GRASIM HCLTECH HDFCBANK HDFCLIFE HEROMOTOCO HINDALCO HINDUNILVR ICICIBANK ITC INDUSINDBK
INFY JSWSTEEL KOTAKBANK LT M&M MARUTI NTPC NESTLEIND ONGC POWERGRID RELIANCE SBILIFE SBIN SUNPHARMA TCS TATACONSUM TATAMOTORS
TATASTEEL TECHM TITAN ULTRACEMCO WIPRO""".split()

def data(sym):
    d, F = prep(load(sym))
    mu, sd = F.mean(0), F.std(0) + 1e-6
    Z = (F - mu) / sd
    idx = np.arange(WIN - 1, len(F) - 1)
    X = np.stack([Z[i - WIN + 1:i + 1] for i in idx]).astype("float32")
    y = F[idx + 1, 0].astype("float32")                 # next-day log return (%)
    return d, mu, sd, X, y, idx, int(len(X) * .85)      # chronological 85/15 split

def score(d, idx, cut, pred):
    close = d.Close.values
    prev, actual = close[idx[cut:]], close[idx[cut:] + 1]
    pc = prev * np.exp(pred / 100)
    ret = np.log(actual / prev) * 100
    return {"mape": float(np.mean(np.abs((actual - pc) / actual)) * 100),
            "base_mape": float(np.mean(np.abs((actual - prev) / actual)) * 100),   # naive "tomorrow = today"
            "dir_acc": float(np.mean(np.sign(pred) == np.sign(ret)) * 100),         # up/down hit rate
            "r2": float(1 - ((actual - pc) ** 2).sum() / ((actual - actual.mean()) ** 2).sum())}

def train_tf(X, y, cut):
    import tensorflow as tf
    tf.keras.utils.set_random_seed(7)
    L = tf.keras.layers
    m = tf.keras.Sequential([L.Input((WIN, len(FEATS))), L.LSTM(64, return_sequences=True), L.Dropout(.2), L.LSTM(32), L.Dense(1)])
    m.compile("adam", "huber")
    m.fit(X[:cut], y[:cut], epochs=30, batch_size=64, validation_split=.1, verbose=0,
          callbacks=[tf.keras.callbacks.EarlyStopping(patience=5, restore_best_weights=True)])
    pred = m.predict(X[cut:], verbose=0).ravel()
    w = {}
    for i, l in enumerate([l for l in m.layers if isinstance(l, L.LSTM)]):
        w[f"W{i}"], w[f"U{i}"], w[f"b{i}"] = l.get_weights()
    w["Wo"], w["bo"] = m.layers[-1].get_weights()
    return pred, w

def train_pt(X, y, cut):
    import torch, torch.nn as nn
    torch.manual_seed(7)
    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.l = nn.LSTM(len(FEATS), 64, 2, batch_first=True, dropout=.2)
            s.o = nn.Linear(64, 1)
        def forward(s, x):
            h, _ = s.l(x)
            return s.o(h[:, -1]).squeeze(-1)
    m = Net()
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
    g = lambda n: getattr(m.l, n).detach().numpy()
    w = {}
    for i in range(2):
        w[f"W{i}"], w[f"U{i}"] = g(f"weight_ih_l{i}").T, g(f"weight_hh_l{i}").T
        w[f"b{i}"] = g(f"bias_ih_l{i}") + g(f"bias_hh_l{i}")
    w["Wo"], w["bo"] = m.o.weight.detach().numpy().T, m.o.bias.detach().numpy()
    return pred, w

def export(sym, kind, pred, w, X, cut):
    w = {k: np.asarray(v, dtype="float32") for k, v in w.items()}
    w64 = {k: v.astype("float64") for k, v in w.items()}
    diff = max(abs(run(w64, X[cut + j]) - float(pred[j])) for j in range(0, min(25, len(pred))))
    if diff > 1e-2:
        raise RuntimeError(f"{sym} {kind}: exported weights disagree with the trained model (max diff {diff:.4f})")
    np.savez_compressed(os.path.join(DIR, f"{key(sym)}_{kind}.npz"), **w)

def train_symbol(sym):
    d, mu, sd, X, y, idx, cut = data(sym)
    meta = {"symbol": sym, "mu": mu.tolist(), "sd": sd.tolist(), "test_days": int(len(X) - cut), "trained_on": str(d.index[-1].date())}
    for kind, fn in (("tf", train_tf), ("pt", train_pt)):
        pred, w = fn(X, y, cut)
        meta[kind] = score(d, idx, cut, pred)
        export(sym, kind, pred, w, X, cut)
    json.dump(meta, open(os.path.join(DIR, key(sym) + ".json"), "w"))
    return meta

def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    force = "--force" in argv
    norm = lambda a: a if a.startswith("^") or a.endswith(".NS") else a.upper() + ".NS"
    syms = [norm(a) for a in args] or ["^NSEI", "^NSEBANK"] + [s + ".NS" for s in NIFTY50]
    ok, bad = [], []
    for n, s in enumerate(syms, 1):
        if not force and os.path.exists(os.path.join(DIR, key(s) + ".json")):
            print(f"[{n}/{len(syms)}] {s}: already trained (use --force to retrain)"); continue
        t0 = time.time()
        try:
            m = train_symbol(s)
            print(f"[{n}/{len(syms)}] {s}: TF MAPE {m['tf']['mape']:.2f}% R2 {m['tf']['r2']:.3f} | PT MAPE {m['pt']['mape']:.2f}% R2 {m['pt']['r2']:.3f} ({time.time()-t0:.0f}s)")
            ok.append(s)
        except Exception as e:
            print(f"[{n}/{len(syms)}] {s}: FAILED - {e}"); bad.append(s)
    print(f"\nDone. Trained {len(ok)}, failed {len(bad)} {bad if bad else ''}")
    print("Next: commit backend/saved/ to GitHub and deploy.")

if __name__ == "__main__":
    main(sys.argv[1:])
