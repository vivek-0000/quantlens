# ---- build the React frontend ----
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# ---- API + static site in one container ----
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 TF_CPP_MIN_LOG_LEVEL=2 DATA_DIR=/data FRONTEND_DIST=/app/dist
WORKDIR /app
RUN pip install --no-cache-dir tensorflow-cpu && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY backend/requirements.txt .
RUN grep -v -E '^(torch|tensorflow)' requirements.txt > r.txt && pip install --no-cache-dir -r r.txt
COPY backend/ .
COPY --from=web /web/dist ./dist
RUN mkdir -p /data
EXPOSE 8000
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
