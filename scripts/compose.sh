#!/bin/sh
# Stack opcional com banco próprio. O instalador nativo e o Docker são independentes.
# shellcheck source=scripts/common.sh
. "$(dirname "$0")/common.sh"
case "$#:${1-}:${2-}" in
    1:iniciar:|1:abrir:|1:status:|1:encerrar:|1:backup:|1:validar:|2:iniciar:--com-modelo) ;;
    *) echo 'Uso: ./scripts/compose.sh iniciar [--com-modelo] | abrir | status | encerrar | backup | validar' >&2; exit 2 ;;
esac
command -v docker >/dev/null || { echo 'Inicie o Docker local.' >&2; exit 1; }
moki_local_stack() {
    ./scripts/docker-local.sh compose -p moki-v2 -f compose.yaml "$@"
}
moki_model_stack() {
    ./scripts/docker-local.sh compose -p moki-v2 -f compose.yaml -f compose.model.yaml "$@"
}
moki_container_backup() {
    mkdir -p .data
    moki_local_stack exec -T api python -B -m infraestrutura.container backup | .venv/bin/python -B -m infraestrutura.recuperar
}
case "$1" in
    validar)
        moki_local_stack config --quiet
        moki_model_stack config --quiet
        echo 'Os dois perfis do Moki são válidos.'
        ;;
    iniciar)
        if [ "${2-}" = "--com-modelo" ]; then
            [ -f .local/model/ready ] && [ -d .local/model/weights ] && [ ! -L .local/model/weights ] && [ ! -L .local/model ] ||
              { echo 'Verifique o modelo com ./scripts/modelo-local.sh.' >&2; exit 1; }
            moki_model_stack build
            moki_model_stack up -d --no-build --wait --wait-timeout 120
        else
            moki_local_stack build
            if moki_model_stack ps -q model | grep -q .; then
                echo 'O perfil com modelo está ativo. Encerre-o antes de iniciar sem modelo.' >&2; exit 1
            fi
            moki_local_stack up -d --no-build --wait --wait-timeout 120
        fi
        echo 'Moki disponível em http://127.0.0.1:8766/moki/ . Use ./scripts/compose.sh abrir para entrar.'
        ;;
    abrir)
        [ "$(uname -s)" = "Darwin" ] || { echo 'A abertura autenticada desta versão requer o Mac.' >&2; exit 1; }
        # Compilar o lançador sem inicializar o servidor nativo ou o Chaves.
        if [ ! -x .local/open-docker ] || [ scripts/open.m -nt .local/open-docker ]; then
            [ ! -L .local/open-docker ] || exit 1
            /usr/bin/clang -fobjc-arc -framework AppKit scripts/open.m -o .local/open-docker
        fi
        moki_local_stack exec -T api python -B -m infraestrutura.container open | .local/open-docker
        ;;
    status) moki_model_stack ps -a ;;
    encerrar) moki_model_stack stop ;;
    backup)
        [ -x .venv/bin/python ] || { echo 'Execute ./scripts/instalar.sh para habilitar a verificação de backup no Mac.' >&2; exit 1; }
        moki_container_backup
        ;;
esac
