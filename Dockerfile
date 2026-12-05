# Stage 1: Build React + TypeScript + Vite frontend
FROM node:22-alpine AS frontend-builder

WORKDIR /app/src/frontend

COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci

COPY src/frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI backend + compiled frontend static assets
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src/backend

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/backend/ ./src/backend/
COPY data/sample_calls.jsonl ./data/sample_calls.jsonl
COPY scripts/ ./scripts/
COPY benchmarks/ ./benchmarks/
COPY --from=frontend-builder /app/src/frontend/dist ./src/frontend/dist

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
