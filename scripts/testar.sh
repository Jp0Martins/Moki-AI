#!/bin/sh
. "$(dirname "$0")/common.sh"
moki_require_stopped
unset MOKI_TEST_LOCAL_MODEL
case "$#:${1-}" in 0:) ;; 1:--completo) export MOKI_A11Y_EXTENDED=1;; *) echo 'Use ./scripts/testar.sh [--completo]' >&2; exit 2;; esac
if [ -d .git ]; then .venv/bin/python scripts/verificar.py; fi
if [ -e Moki_Documentacao_v0.1.docx ]; then shasum -a 256 -c docs/development/originais.sha256; fi
if [ -f .local/model/ready ]; then export MOKI_TEST_LOCAL_MODEL=1; fi
.venv/bin/python -m pytest -q
(cd web && npm run build && npm test)
