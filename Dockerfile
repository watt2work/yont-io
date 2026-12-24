FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS web
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM rust:1.99-slim-bookworm@sha256:f2c004e3d2d8b547e8cf7ffbc29205385f4e71d23e53e4e383065db5e9f822cd AS condition
WORKDIR /build/analytics
COPY analytics/Cargo.toml analytics/Cargo.lock ./
COPY analytics/src src/
RUN CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_OPT_LEVEL=2 cargo build --locked --release --jobs 2

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
# Sites can mount an independently refreshed official signature directory at /var/lib/clamav.
COPY deploy/clamav/ /tmp/yont-io-clamav/
RUN python /tmp/yont-io-clamav/install.py --download /tmp/yont-io-clamav/clamav.deb \
    && freshclam --stdout \
    && clamscan --official-db-only=yes --fail-if-cvd-older-than=14 --no-summary /etc/debian_version \
    && rm -rf /tmp/yont-io-clamav
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /opt/yont-io
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONPATH=/opt/yont-io/server PYTHONDONTWRITEBYTECODE=1
COPY LICENSE NOTICE ./
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev && uv cache clean && useradd --uid 10001 --create-home yont_io
COPY server/ server/
COPY models/ models/
COPY ops/db/extensions.sql ops/db/extensions.sql
COPY --from=web /build/web/dist web/dist
COPY --from=condition /build/analytics/target/release/yont-io-condition /usr/local/bin/yont-io-condition
ENV YONT_IO_SITE_ONLY=1 YONT_IO_CONDITION_BINARY=/usr/local/bin/yont-io-condition
ARG DEPLOY_SHA=unknown
ENV YONT_IO_REVISION=$DEPLOY_SHA
# Build contexts may come from a checkout with umask 077. Keep assets root-owned.
RUN chmod -R a+rX server models ops web
USER 10001
EXPOSE 8000
ENTRYPOINT ["/opt/yont-io/.venv/bin/uvicorn","yont_io.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
