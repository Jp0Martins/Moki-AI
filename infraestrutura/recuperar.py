"""Confere o fluxo do SQLite vindo da instância local e publica um par íntegro."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from server.backup import create
from server.db import DATA

MAX_BYTES = 1024 * 1024 * 1024


def receive(stream, root: Path):
    if root.is_symlink() or not root.is_dir():
        raise ValueError()
    head = stream.read(100)
    if len(head) != 100 or head[:16] != b"SQLite format 3\x00":
        raise ValueError()
    page_size = int.from_bytes(head[16:18], "big")
    if page_size == 1:
        page_size = 65536
    if page_size < 512 or page_size & (page_size - 1):
        raise ValueError()
    length = int.from_bytes(head[28:32], "big") * page_size
    if not 100 < length <= MAX_BYTES:
        raise ValueError()
    with tempfile.TemporaryDirectory(dir=root, prefix=".docker-") as tmp:
        path = Path(tmp) / "docker.sqlite3"
        with path.open("xb") as f:
            f.write(head)
            size = len(head)
            while chunk := stream.read(65536):
                size += len(chunk)
                if size > length:
                    raise ValueError()
                f.write(chunk)
        if size != length:
            raise ValueError()
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT COUNT(*) FROM calls WHERE reservation>0").fetchone()[0]:
                raise ValueError()
        return create(path, root / "backups-docker")[0]


if __name__ == "__main__":
    os.umask(0o077)
    if sys.stdin.isatty():
        raise SystemExit("Use ./scripts/compose.sh backup")
    try:
        snapshot = receive(sys.stdin.buffer, DATA)
    except (OSError, ValueError, sqlite3.Error):
        raise SystemExit(
            "Backup não confirmado. A instância Docker precisa estar ativa e íntegra."
        ) from None
    print("Cópia Docker verificada por restauração local.", snapshot)
