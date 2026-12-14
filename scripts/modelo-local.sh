#!/bin/bash -p
# Sem argumentos instala. --run e --verify jamais baixam dependências ou pesos.
set -eu
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
root=$(pwd -P)
base="$root/.local/model"
src="$root/server/local_model"
py="$base/venv/bin/python"
profile=/usr/bin/sandbox-exec

[ "$#" -le 1 ] || exit 2
if [ "$(/usr/bin/uname -sm)" != 'Darwin arm64' ] || [ ! -x "$profile" ]; then
    echo 'A inferência local requer macOS Apple Silicon com sandbox-exec e Metal.' >&2
    exit 3
fi
for dir in "$root/.local" "$base" "$base/venv" "$base/tmp" "$base/weights"; do
    if [ -L "$dir" ]; then
        echo 'Link inesperado na instalação local do modelo.' >&2
        exit 3
    fi
done

offline() {
    cd "$base"
    exe=$(/bin/realpath "$py")
    case "$exe" in
        "$root"/.local/python/*/bin/python3.12) ;;
        *) echo 'Python 3.12 precisa estar dentro de .local/python.' >&2; exit 3 ;;
    esac
    exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 \
        HOME="$base/tmp" TMPDIR="$base/tmp" \
        HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
        HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_UPDATE_CHECK=1 \
        TOKENIZERS_PARALLELISM=false DO_NOT_TRACK=1 \
        "$profile" -D EXE="$exe" -D LIB="$src" -D MODEL="$base" -D PYTHON="$root/.local/python" \
        -D SCRATCH="$base/tmp" -f "$src/offline.sb" \
        "$py" -I -B "$src/runtime.py" "$1"
}

case "${1-}" in
    --run|--verify) offline "$1" ;;
    '') ;;
    *) echo 'Use ./scripts/modelo-local.sh [--verify|--run]' >&2; exit 2 ;;
esac

if [ ! -x .venv/bin/python ] || ! command -v uv >/dev/null; then
    echo 'Instale primeiro os requisitos do Moki com Python 3.12 e uv.' >&2
    exit 3
fi
mkdir -p "$base/tmp"
if [ -L "$base/ready" ]; then exit 3; fi
rm -f "$base/ready"
uv_bin=$(command -v uv)
run_moki_model_uv() {
    /usr/bin/env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 HOME="$base/tmp" TMPDIR="$base/tmp" \
        UV_LINK_MODE=copy UV_NO_CONFIG=1 UV_NO_PROGRESS=1 UV_NO_PYTHON_DOWNLOADS=1 \
        UV_CACHE_DIR="$base/cache" UV_PYTHON_INSTALL_DIR="$root/.local/python" \
        "$uv_bin" "$@"
}
if [ ! -x "$py" ]; then
    run_moki_model_uv venv --python "$root/.venv/bin/python" "$base/venv"
fi
run_moki_model_uv pip sync --python "$py" --require-hashes --only-binary=:all: "$src/requirements.lock"
/usr/bin/env -i PATH=/usr/bin:/bin LANG=en_US.UTF-8 HOME="$base/tmp" TMPDIR="$base/tmp" \
    "$py" -I -B "$src/download.py"
(offline --verify)
printf '%s\n' 'Qwen3-4B-Instruct-2507 MLX 4-bit' > "$base/ready"
