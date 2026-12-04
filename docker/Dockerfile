# === FaceTrack Pro - Dockerfile ===
# Multi-stage build: compile dependencies once, ship a slim non-root runtime image.
# Build from the project root:  docker build -f docker/Dockerfile -t facetrack-pro .

# === Stage 1: Builder ===
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip wheel cython \
    && pip install --no-cache-dir -r requirements.txt


# === Stage 2: Runtime ===
FROM python:3.11-slim

# OpenCV / MediaPipe / ONNX Runtime system libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 app
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    FACE_MODEL_ROOT=/app/data/models

WORKDIR /app
COPY app/ ./app/
COPY frontend/ ./frontend/
COPY scripts/ ./scripts/
COPY alembic.ini ./
COPY migrations/ ./migrations/

# data/ is a volume (database, models, logs) - it is NOT copied into the image
RUN mkdir -p data/faces data/models data/logs && chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Single worker on purpose: enrollment tokens and the login limiter live in memory
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
