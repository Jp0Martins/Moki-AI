#!/bin/sh
# Atalho para o Finder, sem criar atalhos ou ajustes no restante do Mac.
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ] || [ ! -x .local/open ] || [ ! -f web/dist/index.html ]; then
    printf '%s\n' 'Instale as dependências uma vez. Veja a seção de instalação no README.md.'
    exit 1
fi
exec ./scripts/iniciar.sh "$@"
