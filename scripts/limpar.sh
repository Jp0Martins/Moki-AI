#!/bin/sh
. "$(dirname "$0")/common.sh"
moki_require_stopped
.venv/bin/python - <<'PY'
from pathlib import Path
import shutil
root=Path.cwd()
for folder in (".local/npm-cache",".local/playwright",".local/uv-cache",".local/ruff",".local/audit-cache",".local/test-tmp",".local/tmp",".local/model/cache",".pytest_cache","web/test-results","web/playwright-report"):
    path=root/folder
    if path.is_dir() and not path.is_symlink() and path.resolve()==path:
        shutil.rmtree(path)
for name in ("server","tests","scripts"):
    for path in (root/name).rglob("__pycache__"):
        if not path.is_symlink() and path.resolve()==path:
            shutil.rmtree(path)
print("Caches de desenvolvimento removidos. Banco, cópias, credenciais, modelo, dependências e build preservados.")
PY
