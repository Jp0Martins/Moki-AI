#!/bin/sh
# Ensaio de instalação de uma única revisão local já conferida pelo empacotador.
. "$(dirname "$0")/common.sh"
moki_require_stopped
case "$#:${1-}" in 0:|1:--com-modelo) ;; *) echo 'Use ./scripts/conferir-pacote.sh [--com-modelo]' >&2; exit 2;; esac
./scripts/preparar-implantacao.sh
name="moki-v2-$(git rev-parse --short=12 HEAD)"
(cd release && /usr/bin/shasum -a 256 -c "$name.sha256")
root=$(pwd -P)
work=$(mktemp -d "$root/.local/ensaio-XXXXXX")
moki_clear_trial() {
    if [ -f "$work/Moki/.data/server.lock" ]; then
        (cd "$work/Moki" && ./scripts/encerrar.sh) || {
            echo "Verifique o serviço da cópia em $work antes de removê-la." >&2
            return 1
        }
    fi
    case "$work" in
       "$root"/.local/ensaio-??????) [ ! -L "$work" ] && /bin/rm -rf "$work" ;;
       *) return 1 ;;
    esac
}
trap moki_clear_trial EXIT
trap 'exit 1' HUP INT TERM
/usr/bin/unzip -q "release/$name.zip" -d "$work"
(
    cd "$work/Moki"
    [ -x ./scripts/instalar.sh ] && [ -x "./Abrir Moki.command" ] || exit 1
    if [ "${1-}" = "--com-modelo" ]; then
        "$root/scripts/modelo-local.sh" --verify
        mkdir -p .local/model
        /bin/cp -cR "$root/.local/model/weights" .local/model/
    fi
    ./scripts/instalar.sh "$@"
    ./scripts/status.sh
    if ./scripts/configurar-openai.sh </dev/null; then
        echo "Cópia não deve configurar credenciais." >&2
        exit 1
    fi
    touch .ensaio-isolado
    .venv/bin/python -B scripts/ensaio-reinicio.py
    ./scripts/backup.sh --verificar
    if [ "${1-}" = "--com-modelo" ]; then
        ./scripts/modelo-local.sh --verify
        MOKI_TEST_LOCAL_MODEL=1 .venv/bin/python -B -m pytest -q tests/test_core.py::test_real_local_context
    fi
)
echo 'Pacote instalado e validado em cópia isolada.'
