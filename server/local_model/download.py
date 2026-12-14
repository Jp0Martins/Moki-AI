"""Exclusivo da instalação. Baixa somente os nove arquivos do manifesto fixo."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import MANIFEST, WEIGHTS, valid_file, verify_weights  # noqa: E402

REPO = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
REVISION = "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b"


def download() -> None:
    os.umask(0o077)
    if WEIGHTS.is_symlink():
        raise SystemExit("A pasta de pesos não pode ser um link.")
    WEIGHTS.mkdir(exist_ok=True)
    for name, meta in MANIFEST.items():
        if not re.fullmatch(r"[a-z][a-z_.]+", name):
            raise SystemExit("Nome inesperado no manifesto.")
        dest = WEIGHTS / name
        if valid_file(dest, meta):
            continue
        if dest.exists() or dest.is_symlink():
            raise SystemExit(f"Arquivo inesperado em {dest}. Revise o item antes de instalar.")
        print(f"Baixando {name} ({meta['size']:,} bytes)...", flush=True)
        with tempfile.TemporaryDirectory(dir=WEIGHTS.parent / "tmp") as scratch:
            part = Path(scratch) / name
            cmd = [
                "/usr/bin/curl", "-q", "--fail", "--show-error", "--silent",
                "--location", "--proto", "=https", "--proto-redir", "=https",
                "--retry", "2", "--connect-timeout", "15", "--max-time", "1800",
                "--max-filesize", str(meta["size"]), "-o", str(part),
                f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}",
            ]
            run = subprocess.run(cmd, env={"PATH": "/usr/bin:/bin"}, check=False)
            if run.returncode or not valid_file(part, meta):
                raise SystemExit(f"Falha no download ou na integridade de {name}.")
            part.rename(dest)
    verify_weights(WEIGHTS)


if __name__ == "__main__":
    download()
