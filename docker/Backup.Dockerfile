FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client tzdata \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 backup
RUN pip install --no-cache-dir "cryptography>=44,<47"

WORKDIR /app
COPY scripts/ ./scripts/
RUN mkdir -p /app/backups /app/data/faces && chown -R backup:backup /app
USER backup

ENTRYPOINT ["python"]
CMD ["scripts/schedule_backups.py", "--help"]
