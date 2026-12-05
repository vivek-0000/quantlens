import time, numpy as np, pandas as pd, yfinance as yf
FEATS = ["ret", "rsi", "macd", "hist", "pctb", "atrp", "vol"]
_cache = {}

def load(symbol, years=12):
    hit = _cache.get(symbol)
    if hit and time.time() - hit[0] < 1800:
        return hit[1].copy()
    df = yf.download(symbol, period=f"{years}y", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    if len(df) < 400:
        raise ValueError(f"Not enough data for {symbol}")
    _cache[symbol] = (time.time(), df)
    return df.copy()

def indicators(df):
    d, c = df.copy(), df.Close
    dl = c.diff()
    g = dl.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    l = (-dl.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + g / l.replace(0, np.nan))
    d["macd"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    d["signal"] = d.macd.ewm(span=9, adjust=False).mean()
    d["hist"] = d.macd - d.signal
    m, s = c.rolling(20).mean(), c.rolling(20).std()
    d["bb_mid"], d["bb_up"], d["bb_lo"] = m, m + 2 * s, m - 2 * s
    tr = pd.concat([d.High - d.Low, (d.High - c.shift()).abs(), (d.Low - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()
    return d

def feature_matrix(d):
    c = d.Close
    return pd.DataFrame({
        "ret": np.log(c / c.shift()) * 100,
        "rsi": d.rsi / 100 - .5,
        "macd": d.macd / c * 100,
        "hist": d.hist / c * 100,
        "pctb": (c - d.bb_lo) / (d.bb_up - d.bb_lo) - .5,
        "atrp": d.atr / c * 100,
        "vol": np.log(d.Volume.replace(0, np.nan)).diff().clip(-1, 1),
    }, index=d.index)
