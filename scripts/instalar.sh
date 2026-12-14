#!/bin/sh
. "$(dirname "$0")/common.sh"
[ "$(uname -sm)" = "Darwin arm64" ] || { echo "Requer Mac Apple Silicon."; exit 1; }
for tool in uv node npm clang; do
    command -v "$tool" >/dev/null || { echo "Falta $tool. Consulte README.md."; exit 1; }
done
node -e 'const [a,b]=process.versions.node.split(".").map(Number); if(a<22||a===22&&b<12) process.exit(1)' || { echo "Use Node 24."; exit 1; }
case "$#:${1-}" in 0:|1:--com-modelo) ;; *) echo 'Use ./scripts/instalar.sh [--com-modelo]' >&2; exit 2;; esac
moki_require_stopped
if [ ! -x .venv/bin/python ]; then
    uv venv --managed-python --python 3.12.14 .venv
fi
uv pip sync --python .venv/bin/python --require-hashes --only-binary=:all: requirements.lock
uv pip check --python .venv/bin/python
./scripts/configurar-openai.sh --build
/usr/bin/clang -fobjc-arc -framework AppKit scripts/open.m -o .local/open
(cd web && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
if [ "${1-}" = "--com-modelo" ]; then ./scripts/modelo-local.sh; fi
echo "Instalação concluída. Use ./scripts/iniciar.sh"
