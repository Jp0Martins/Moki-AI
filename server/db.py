"""Persistência local. Cada thread e processo abre sua própria conexão."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".data"
DB = DATA / "moki.sqlite3"


class Problem(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def uid():
    return str(uuid4())


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=8, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute("PRAGMA max_page_count=262144")
    return db


def initialize(path=DB):
    path.parent.mkdir(0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.is_symlink():
        raise RuntimeError("Diretório de dados inválido.")
    db = connect(path)
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            raise RuntimeError("Versão de banco desconhecida.")
        db.executescript((ROOT / "server/schema.sql").read_text())
        os.chmod(path, 0o600)
    finally:
        db.close()


@contextmanager
def transaction(path, write=False):
    if not path.is_file():
        raise Problem(503, "Banco indisponível.")
    db = connect(path)
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def rows(db, sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


def one(db, sql, *args):
    row = db.execute(sql, args).fetchone()
    if row is None:
        raise Problem(404, "Registro não encontrado neste projeto.")
    return dict(row)


def insert(db, table, **fields):
    """Tabela e colunas são constantes internas. Os valores são parâmetros."""
    record = {"id": uid(), "created_at": now(), **fields}
    db.execute(
        f"INSERT INTO {table} ({','.join(record)}) VALUES ({','.join('?' for _ in record)})",
        list(record.values()),
    )
    return record


def audit(db, pid, event, detail):
    insert(db, "activity", project_id=pid, event=event, detail=detail)
    db.execute("UPDATE control SET revision=revision+1")
    db.execute("UPDATE projects SET updated_at=? WHERE id=?", (now(), pid))


def project(db, pid, writable=False):
    item = one(db, "SELECT * FROM projects WHERE id=?", pid)
    item["archived"] = bool(item["archived"])
    if item["archived"] and writable:
        raise Problem(409, "Restaure o projeto antes de fazer alterações.")
    return item


def enabled(db):
    state = one(db, "SELECT * FROM control")
    if state["emergency"]:
        raise Problem(423, "Parada de emergência ativa.")
    return state["epoch"]


def limit(db, table, pid, maximum):
    if (
        db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE project_id=?", (pid,)
        ).fetchone()[0]
        >= maximum
    ):
        raise Problem(409, f"Limite local de {maximum} registros atingido.")
