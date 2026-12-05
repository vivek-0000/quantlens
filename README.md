# QuantLens – NSE stock forecasting (TensorFlow + PyTorch LSTM, FastAPI, React)
No login. Search covers every NSE-listed equity plus NIFTY 50 and Bank Nifty.

## Run on your PC
Needs Python 3.10–3.12 and Node 18+.
Terminal 1:  cd backend && python -m venv venv && venv\Scripts\activate && pip install -r requirements.txt && uvicorn main:app --reload --port 8000
Terminal 2:  cd frontend && npm install && npm run dev      -> open http://localhost:5173
(Mac/Linux: use `source venv/bin/activate`.)

The first forecast for each stock trains both LSTMs (1–3 min on CPU); weights are cached in backend/saved/.
The stock list is NSE's EQUITY_L.csv, cached in backend/data/. If NSE blocks the download, save
https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv as backend/data/equity_l.csv (a 50-stock list is the fallback).
Endpoints: /api/search?q=, /api/stocks, /api/history/{sym}, /api/indicators/{sym}, /api/predict/{sym}?model=tf|pt&horizon=30, /api/compare/{sym}.
Educational tool, not investment advice.
