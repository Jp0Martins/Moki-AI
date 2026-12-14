"""Valida o conjunto versionado e produz, sob demanda, pacote apenas de fontes."""

import argparse
import hashlib
import io
import os
import tempfile
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {
    ".local",
    ".data",
    "node_modules",
    "__pycache__",
    "dist",
    "release",
    ".venv",
    "test-results",
    ".pytest_cache",
    "backups",
}
SECRETS = re.compile(
    rb"(?:sk-[a-zA-Z0-9_-]{26,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|#token=[a-zA-Z0-9_-]{32,})"
)
ALLOWED = (
    "README.md",
    "Abrir Moki.command",
    "AGENTS.md",
    "CLAUDE.md",
    "handoff-claude-code",
    ".gitattributes",
    "CHANGELOG.md",
    "requirements.in",
    "requirements.lock",
    "requirements-tools.in",
    "pyproject.toml",
    ".gitignore",
    ".dockerignore",
    "compose.yaml",
    "compose.model.yaml",
    "infraestrutura",
    "scripts",
    "server",
    "web",
    "tests",
    "docs",
    "assets",
    "examples",
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def check(name, data):
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or path.parts[0] not in ALLOWED
        or EXCLUDED.intersection(path.parts)
        or path.name.startswith(".env")
        or path.suffix.lower()
        in (".sqlite", ".db", ".sqlite3", ".pem", ".key", ".docx", ".jpg", ".log")
    ):
        raise SystemExit("Arquivo fora da distribuição: " + name)
    if SECRETS.search(data):
        raise SystemExit("Possível segredo. Revise " + name + " antes de continuar.")


def scan():
    index = git("ls-files", "--stage", "-z").split(b"\0")
    for entry in filter(None, index):
        mode, name = entry.split(b"\t", 1)
        if mode.split()[0] not in (b"100644", b"100755"):
            raise SystemExit("Links e submódulos não são distribuídos.")
        file = name.decode()
        check(file, git("show", ":" + file))
    print(f"Índice verificado, {len(index) - 1} arquivos.")


def publish(path, data):
    """Repetir uma exportação íntegra é seguro. Nunca substituir um destino."""
    if (
        path.is_symlink()
        or path.exists()
        and (
            not path.is_file() or path.stat().st_size != len(data) or path.read_bytes() != data
        )
    ):
        raise SystemExit("Destino de pacote ocupado ou alterado. Confira " + path.name)
    if path.exists():
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def package():
    if git("status", "--porcelain").strip():
        raise SystemExit("Conclua a revisão das alterações locais antes de empacotar.")
    release = ROOT / "release"
    if release.is_symlink():
        raise SystemExit("Diretório de saída inválido.")
    release.mkdir(exist_ok=True, mode=0o700)
    revision = git("rev-parse", "--short=12", "HEAD").decode().strip()
    dest = release / f"moki-v2-{revision}.zip"
    raw = git("archive", "--format=zip", "--prefix=Moki/", "HEAD")
    with ZipFile(io.BytesIO(raw)) as z:
        for item in z.infolist():
            if not item.is_dir():
                check(item.filename.removeprefix("Moki/"), z.read(item))
        if z.testzip():
            raise SystemExit("Pacote corrompido.")
    digest = hashlib.sha256(raw).hexdigest()
    publish(dest, raw)
    publish(dest.with_suffix(".sha256"), (digest + "  " + dest.name + "\n").encode())
    print("Pacote local verificado:", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pacote", action="store_true")
    args = parser.parse_args()
    if (ROOT / ".git").is_dir():
        scan()
    elif args.pacote:
        raise SystemExit("Empacote apenas no repositório local.")
    if args.pacote:
        package()
