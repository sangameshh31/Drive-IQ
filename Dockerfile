# DriveIQ backend (FastAPI)
# Build: docker build -t driveiq-api .
# Run:   docker run -p 8000:8000 -e GEMINI_API_KEY=... driveiq-api

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY frontend ./frontend
COPY scripts ./scripts
COPY .env.example ./.env.example
COPY README.md ARCHITECTURE.md CONTRIBUTING.md ./

RUN mkdir -p /app/data /app/vector_store

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
