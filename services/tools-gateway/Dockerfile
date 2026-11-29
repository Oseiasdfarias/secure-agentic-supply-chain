# Build context: repository root (the gateway depends on workspace packages).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Workspace members are installed from source, so code changes re-run `uv sync` (a deps-only layer is a
# future optimisation: `uv sync --no-install-workspace` before copying the sources).
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY services ./services
COPY tools ./tools
RUN uv sync --frozen --no-dev --package supplychain-tools-gateway

RUN useradd --system --uid 10001 gateway
USER gateway

ENV HOST=0.0.0.0 PORT=8101 DATA_DIR=/data
EXPOSE 8101
CMD ["/app/.venv/bin/python", "-m", "supplychain.tools_gateway"]
