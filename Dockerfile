# Stage 1: Build React + Tailwind frontend
FROM node:22-slim AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Python + Playwright runtime
FROM mcr.microsoft.com/playwright/python:v1.52.0-noble

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CONFIG_DIR=/config \
    INCOMING_DIR=/incoming \
    ARCHIVE_DIR=/archive \
    STORAGE_ROOT_DIR=/storage \
    TMP_UPLOAD_DIR=/tmp/uploads \
    STATIC_DIR=/app/static \
    PORT=8080

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install chromium

COPY backend/app ./app
COPY --from=frontend-builder /build/frontend/dist ./static

RUN mkdir -p /config /incoming /archive /storage /tmp/uploads

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
