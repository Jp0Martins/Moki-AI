"""Backup online do SQLite e verificação por restauração em diretório privado."""

import hashlib
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .db import DB, sha

BACKUPS = DB.parent / "backups"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_database(source, destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Destino já existe.")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst, pages=256, sleep=0.1)
            dst.execute("PRAGMA journal_mode=DELETE")


def verify(snapshot):
    checksum = snapshot.with_suffix(".sha256")
    if digest(snapshot) != checksum.read_text().strip():
        raise ValueError("SHA-256 da cópia não confere.")
    with tempfile.TemporaryDirectory(dir=snapshot.parent, prefix=".verify-") as tmp:
        path = Path(tmp) / "restore.sqlite3"
        copy_database(snapshot, path)
        with closing(sqlite3.connect(path)) as db:
            if (
                db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchall()
            ):
                raise ValueError("Inconsistência no banco.")
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("Versão de banco não homologada.")
            for data, expected in db.execute("SELECT data,sha256 FROM documents"):
                if sha(data) != expected:
                    raise ValueError("Um arquivo falhou na verificação.")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='web_results'").fetchone():
                for text, expected in db.execute("SELECT excerpt,sha256 FROM web_results"):
                    if sha(text.encode()) != expected:
                        raise ValueError("Um recorte web falhou na verificação.")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='intel_items'").fetchone():
                for text, expected in db.execute("SELECT text,sha256 FROM intel_items"):
                    if sha(text.encode()) != expected:
                        raise ValueError("Um item de inteligência falhou na verificação.")
                for content, expected in db.execute("SELECT content,sha256 FROM intel_assessments"):
                    if sha(content.encode()) != expected:
                        raise ValueError("Uma avaliação de inteligência falhou na verificação.")
            db.execute("INSERT INTO chunks(chunks) VALUES('integrity-check')")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='context_fts'").fetchone():
                db.execute("INSERT INTO context_fts(context_fts) VALUES('integrity-check')")
            return {
                table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "projects",
                    "documents",
                    "operations",
                    "evidence",
                    "calls",
                )
            }


def create(path=DB, folder=BACKUPS):
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Banco ausente ou caminho inválido.")
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = folder / datetime.now(UTC).strftime("moki-%Y%m%dT%H%M%S-%fZ.sqlite3")
    checksum = target.with_suffix(".sha256")
    if target.exists() or target.is_symlink() or checksum.exists() or checksum.is_symlink():
        raise FileExistsError("Destino de backup já existe.")
    # O diretório fica no mesmo volume. O verificador só enumera nomes finais.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".preparo-") as tmp:
        staged = Path(tmp) / target.name
        staged_hash = staged.with_suffix(".sha256")
        copy_database(path, staged)
        staged.chmod(0o600)
        with staged.open("rb") as snapshot:
            os.fsync(snapshot.fileno())
        with staged_hash.open("x") as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(digest(staged) + "\n")
            out.flush()
            os.fsync(out.fileno())
        counts = verify(staged)
        # Links físicos são atômicos e falham se o destino existir. O nome do
        # banco só fica visível depois que o checksum verificado está disponível.
        os.link(staged_hash, checksum)
        try:
            os.link(staged, target)
        except BaseException:
            # Se o link do banco foi criado antes de uma interrupção, o par é válido.
            published = target.exists() and target.samefile(staged)
            if not published and checksum.exists() and checksum.samefile(staged_hash):
                checksum.unlink()
            raise
    return target, counts


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["--verificar"]:
        candidates = sorted(BACKUPS.glob("moki-*.sqlite3"))
        if not candidates:
            raise SystemExit("Nenhuma cópia encontrada.")
        result = verify(candidates[-1])
    elif not sys.argv[1:]:
        target, result = create()
        print(target)
    else:
        raise SystemExit("Use backup.sh ou backup.sh --verificar.")
    print("Restauração isolada e integridade conferidas.", result)
