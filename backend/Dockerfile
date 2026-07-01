# --- BUILD STAGE ---
FROM python:3.10-slim as builder

WORKDIR /app

# Install system compilation packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install packages into user path to copy easily
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# --- RUN STAGE ---
FROM python:3.10-slim as runner

WORKDIR /app

# Install runtime postgres dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed python dependencies and app files
COPY --from=builder /root/.local /root/.local
COPY app/ app/

# Update Path
ENV PATH=/root/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
