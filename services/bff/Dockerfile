# Build context: repository root. Stage 1 builds the panel; stage 2 serves it from the BFF (one origin).
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY services ./services
COPY tools ./tools
RUN uv sync --frozen --no-dev --package supplychain-bff
COPY --from=web /web/dist ./web/dist
RUN useradd --system --uid 10001 app
USER app
ENV HOME=/tmp HOST=0.0.0.0 PORT=8000 WEB_DIR=/app/web/dist
EXPOSE 8000
CMD ["/app/.venv/bin/python", "-m", "supplychain.bff"]
