# Build context: repository root (the service depends on workspace packages).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY services ./services
COPY tools ./tools
RUN uv sync --frozen --no-dev --package supplychain-kb-specialist

COPY policy ./policy
RUN useradd --system --uid 10001 app
USER app

ENV HOME=/tmp HOST=0.0.0.0 PORT=9000
EXPOSE 9000
CMD ["/app/.venv/bin/python", "-m", "supplychain.kb_specialist"]
