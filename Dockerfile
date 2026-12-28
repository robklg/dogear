# SPDX-License-Identifier: GPL-3.0-or-later
#
# The images of the three components, one target each. `make build` builds
# them from the root of the repository.
#
#   core-server   Runs the core server. The same image applies the migrations
#                 and creates an account, with another command:
#                   python -m dogear_adapters.postgres.migrate
#                   python -m dogear_api.cli create-account <name> <role>
#                   python -m dogear_api.cli export-kept [choices]
#   worker        Runs the assessment worker. It holds no database driver.
#   browser-app   Serves the built browser app.
#
# A base image is pinned by its digest. The tag before it tells a person and
# Renovate which version that is.

# --- Core server and worker ---------------------------------------------------

FROM python:3.14.11-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76 AS python

# uv installs the packages that uv.lock names. This version builds the
# workspace packages itself: it is the build backend that they ask for
# (uv_build in server/*/pyproject.toml).
FROM ghcr.io/astral-sh/uv:0.11.16@sha256:440fd6477af86a2f1b38080c539f1672cd22acb1b1a47e321dba5158ab08864d AS uv

FROM python AS python-build
COPY --from=uv /uv /usr/local/bin/uv
# The packages are installed as copies under /opt/dogear, on the Python of
# the base image, so that a later stage takes that directory and nothing else.
ENV UV_PROJECT_ENVIRONMENT=/opt/dogear \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1
WORKDIR /build
COPY pyproject.toml uv.lock .python-version ./
COPY server/ server/

FROM python-build AS core-server-build
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package dogear-api

# The worker and the packages it names, and no package of the core server.
FROM python-build AS worker-build
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package dogear-worker

# What both images run on: no installer, and an account without rights.
FROM python AS python-runtime
RUN python -m pip uninstall --yes pip \
    && useradd --uid 10001 --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin dogear
ENV PATH=/opt/dogear/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
USER 10001:10001

FROM python-runtime AS core-server
COPY --from=core-server-build /opt/dogear /opt/dogear
EXPOSE 8000
CMD ["python", "-m", "dogear_api.serve", "--host", "0.0.0.0", "--port", "8000"]

FROM python-runtime AS worker
COPY --from=worker-build /opt/dogear /opt/dogear
EXPOSE 8001
CMD ["python", "-m", "dogear_worker.serve", "--host", "0.0.0.0", "--port", "8001"]

# --- Browser app --------------------------------------------------------------

FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS browser-app-build
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund
COPY web/ ./
# The mock API answers in `make run-web` only. The image holds no part of it.
ENV VITE_MOCK_API=false
RUN npm run build \
    && rm dist/mockServiceWorker.js

# nginx as its own account, on a port that needs no rights. It writes its
# process id and its temporary files to /tmp: a container with a read-only
# root file system starts only with a writable /tmp.
FROM nginxinc/nginx-unprivileged:1.30.6-alpine-slim@sha256:5d8bb9437d74a600ec5dbf90c035451c724dc33eac8d3a71078f6f8612c345f6 AS browser-app
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=browser-app-build /build/dist /srv/browser-app
EXPOSE 8080
USER 101:101
