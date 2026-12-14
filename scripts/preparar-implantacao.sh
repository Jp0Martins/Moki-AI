#!/bin/sh
. "$(dirname "$0")/common.sh"
# Somente um pacote local. Não acessa nem cria arquivos no HomeLab.
exec .venv/bin/python scripts/verificar.py --pacote
