#!/bin/sh
# Inclusão privada dos scripts do Moki.
set -eu
umask 077
cd "$(dirname "$0")/.."
for directory in .local .local/tmp .data .venv; do
    if [ -L "$directory" ]; then echo "Link inesperado em $directory." >&2; exit 1; fi
done
mkdir -p .local/tmp
export UV_CACHE_DIR="$PWD/.local/uv-cache" UV_PYTHON_INSTALL_DIR="$PWD/.local/python" UV_NO_CONFIG=1
export TMPDIR="$PWD/.local/tmp" PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME OPENAI_API_KEY
export npm_config_cache="$PWD/.local/npm-cache"

moki_require_stopped() {
    if [ -f .data/server.lock ] && [ -x .venv/bin/python ]; then
        .venv/bin/python -IB - <<'PY'
import fcntl
with open(".data/server.lock", "rb") as f:
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Encerre o Moki com ./scripts/encerrar.sh antes da manutenção.")
PY
    fi
}
