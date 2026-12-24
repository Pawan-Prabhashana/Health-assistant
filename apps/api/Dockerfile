# syntax=docker/dockerfile:1

FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.8.4 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first, so editing the source does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Bake in the embedding model and tokenizer, so a container starts without
# downloading anything.
ENV FASTEMBED_CACHE_PATH=/models/fastembed TIKTOKEN_CACHE_DIR=/models/tiktoken
RUN /app/.venv/bin/python -c "\
import tiktoken; from fastembed import TextEmbedding; \
tiktoken.get_encoding('cl100k_base'); \
TextEmbedding('sentence-transformers/all-MiniLM-L6-v2', cache_dir='/models/fastembed')"

COPY README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

FROM python:3.13-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/models/fastembed \
    TIKTOKEN_CACHE_DIR=/models/tiktoken \
    HF_HUB_OFFLINE=1
RUN useradd --system --uid 1001 --no-create-home sahana
WORKDIR /app

# Read-only for the service user. The explicit modes keep the image correct even
# when the checkout has restrictive permissions.
COPY --from=builder --chmod=a=rX,u+w /models /models
COPY --from=builder /app/.venv /app/.venv
COPY --chmod=a=rX,u+w src ./src
COPY --chmod=a=rX,u+w alembic ./alembic
COPY --chmod=a=rX,u+w data ./data
COPY --chmod=0644 alembic.ini ./

USER sahana
EXPOSE 8000
CMD ["uvicorn", "sahana_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
