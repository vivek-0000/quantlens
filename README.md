# QuantLens – NSE forecasts (TensorFlow + PyTorch LSTM, FastAPI, React)
Search covers every NSE-listed stock (charts, RSI, MACD, Bollinger for all). AI forecasts (next day to 60 days, ATR intervals)
work for the stocks you train. Training happens on your PC; the server only runs tiny numpy copies of the models, so it fits Render's free 512 MB tier.

## 1. Train on your PC (once, ~2-5 min per stock)
Python 3.11 (64-bit).
    cd backend
    python -m venv venv && venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
    pip install -r requirements-train.txt
    python train.py                 # NIFTY 50 + NIFTY + Bank Nifty
    python train.py TCS INFY ITC    # or only some stocks
Results land in backend/saved/ (about 350 KB per stock). It prints MAPE and R2 for both models and checks the export matches.

## 2. Run on your PC
Terminal 1 (backend folder, venv active):  pip install -r requirements.txt   then   uvicorn main:app --port 8000
Terminal 2:  cd frontend && npm install && npm run dev      -> http://localhost:5173

## 3. Deploy free on Render
1. After step 2 works, backend/data/equity_l.csv (NSE stock list) exists. Keep it, and keep backend/saved/ too.
2. Push everything to GitHub: git init, git add ., git commit -m "QuantLens", then add the remote and push.
3. Render: New > Web Service > your repo > Language: Docker > Instance type: Free. No env vars, no disk.
4. Health check path: /api/health. Deploy (first build ~5-10 min).
Free tier: sleeps after 15 min idle (about 1 min to wake). To add stocks: train, commit backend/saved/, push.
