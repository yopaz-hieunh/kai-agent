FROM python:3.13-slim

# Install system dependencies for PDF parsing (pdf2image requires poppler-utils) and OpenCV
RUN apt-get update && apt-get install -y \
    poppler-utils \
    libpq-dev \
    gcc \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install uv package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Sync project dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy source code
COPY . .

# Ensure upload directory exists
RUN mkdir -p uploads

# Expose application ports (FastAPI backend, Mock API, Gradio UI)
EXPOSE 8000 8001 7860

# Run FastAPI app
CMD ["uv", "run", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
