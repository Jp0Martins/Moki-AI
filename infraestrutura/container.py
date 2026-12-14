"""Controles locais de uma instalação Docker. Não montar o banco do Mac."""

import http.client
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from server.access import ADDRESS, ticket
from server.db import DB
from server.isolation import CONTAINER


def check():
    conn = http.client.HTTPConnection(ADDRESS, timeout=2)
    try:
        conn.request("GET", "/moki/health")
        response = conn.getresponse()
        if response.status != 200 or json.loads(response.read(512)) != {
            "service": "moki",
            "version": 2,
        }:
            raise SystemExit(1)
    finally:
        conn.close()


def backup():
    # Snapshot de WAL pelo mecanismo online do SQLite. Nenhum ingresso ou socket.
    src = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    with tempfile.TemporaryDirectory(dir=DB.parent) as tmp:
        path = Path(tmp) / "moki.sqlite3"
        dst = sqlite3.connect(path)
        try:
            src.backup(dst, pages=128)
            if (
                dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or dst.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise SystemExit("Backup não passou na conferência.")
        finally:
            dst.close()
            src.close()
        with path.open("rb") as f:
            while block := f.read(65536):
                sys.stdout.buffer.write(block)


def main():
    os.umask(0o077)
    if not CONTAINER or not DB.is_file():
        raise SystemExit(1)
    check()
    if sys.argv[1:] == ["health"]:
        return
    if sys.argv[1:] == ["backup"] and not sys.stdout.isatty():
        return backup()
    if sys.argv[1:] == ["open"] and not sys.stdout.isatty():
        sys.stdout.write("http://" + ADDRESS + "/moki/#token=" + ticket(DB))
        return
    raise SystemExit(1)


if __name__ == "__main__":
    main()
