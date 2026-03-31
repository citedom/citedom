FROM python:3.12-slim

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Install Steel CLI (Rust binary via official installer)
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl ca-certificates && \
    curl -LsSf https://steel.dev/install.sh | sh && \
    ln -sf /root/.steel/bin/steel /usr/local/bin/steel || true && \
    apt-get purge -y curl && \
    apt-get autoremove -y && \
    rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy source code
COPY src/ src/
COPY config.yaml ./

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "geo_optimizer.api:app", "--host", "0.0.0.0", "--port", "8000"]
