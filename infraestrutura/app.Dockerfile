FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS frontend
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS base
WORKDIR /app
ENV HOME=/tmp TMPDIR=/tmp LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: \
        --require-hashes -r requirements.lock && python -m pip check

FROM base AS parser
RUN install -d -o 10001 -g 10001 -m 0700 /run/moki
COPY server/capabilities/ server/capabilities/
COPY server/parser.py server/
COPY infraestrutura/peer.py infraestrutura/
USER 10001:10001
CMD ["python","-IB","/app/infraestrutura/peer.py","parser"]

FROM base AS api
RUN install -d -o 10001 -g 10001 -m 0700 /app/.data /run/parser /run/model
ENV MOKI_CONTAINER=1
COPY server/ server/
COPY infraestrutura/container.py infraestrutura/
COPY --from=frontend /web/dist/ web/dist/
USER 10001:10001
CMD ["python","-B","-m","server.runtime","serve"]
