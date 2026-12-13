FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ .
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core ca-certificates tesseract-ocr tesseract-ocr-tur tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
ARG SPEECH=0
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked if [ "$SPEECH" = 1 ]; then uv sync --frozen --no-dev --extra speech; else uv sync --frozen --no-dev; fi && mkdir /app/data /app/.secrets && chown 10001:10001 /app/data /app/.secrets
COPY LICENSE NOTICE THIRD_PARTY_NOTICES.md README.md ./
COPY docs/GUIDE.md docs/GUIDE.md
COPY packages packages
COPY apps/api apps/api
COPY apps/mcp_server.py apps/mcp_server.py
COPY --from=web /web/dist apps/web/dist
ENV OPENTUBE_DOCKER=1
USER 10001:10001
EXPOSE 3000
CMD [".venv/bin/uvicorn","apps.api.main:app","--host","0.0.0.0","--port","3000"]
