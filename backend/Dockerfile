# FROM python:3.12

# ENV PYTHONUNBUFFERED=1
# WORKDIR /app/backend

# COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/

# ENV PATH="/app/backend/.venv/bin:$PATH"
# ENV UV_COMPILE_BYTECODE=1
# ENV UV_LINK_MODE=copy
# ENV UV_NO_MANAGED_PYTHON=1
# ENV PYTHONPATH=/app

# RUN apt-get update && apt-get install -y --no-install-recommends \
#     curl \
#     && rm -rf /var/lib/apt/lists/*

# COPY . /app/backend

# RUN chmod +x /app/backend/scripts/prestart.sh


# RUN --mount=type=cache,target=/root/.cache/uv \
#     uv sync --frozen

# CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]

FROM python:3.12

ENV PYTHONUNBUFFERED=1
WORKDIR /app/backend

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/

# Environment setup
ENV PATH="/app/backend/.venv/bin:$PATH" \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_MANAGED_PYTHON=1 \
    PYTHONPATH=/app/backend

# Copy dependency files first for caching
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

# Copy application code
COPY . /app/backend

# Final sync and permissions
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen && \
    chmod +x /app/backend/scripts/prestart.sh

# Default command (overridden by compose for worker/flower)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]