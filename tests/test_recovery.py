import subprocess
import sys

import pytest

from server import backup, isolation, operations
from server.api import demo_sources, new_project
from server.contracts import Operation, Project
from server.db import initialize, transaction
from server.knowledge import add_file, workspace


def test_backup_with_unfinished_work(tmp_path):
    path = tmp_path / "fixture.db"
    initialize(path)
    with transaction(path, True) as db:
        pid = new_project(db, Project(name="Teste", goal="Concluir após backup"))["id"]
        ids = [add_file(db, pid, n, b, t, "laboratório") for n, b, t in demo_sources()]
        operations.create(
            db,
            pid,
            Operation(
                kind="research",
                goal="Calendário da coleta",
                criteria="ler arquivos",
                document_ids=ids[:2],
            ),
        )
    operations.tick(path, 0)
    operations.tick(path, 0)
    target, counts = backup.create(path, tmp_path / "privado")
    assert (
        counts["documents"] == 3
        and counts["operations"] == 1
        and counts["evidence"] > 0
    )
    restored = tmp_path / "restore.db"
    backup.copy_database(target, restored)
    initialize(restored)
    while operations.tick(restored, 0):
        pass
    with transaction(restored) as db:
        w = workspace(db, pid)
        assert w["operations"][0]["status"] == "completed"
        assert len(w["reports"]) == 1
    with transaction(path) as db:
        assert workspace(db, pid)["operations"][0]["status"] == "running"
    target.write_bytes(b"copia corrompida de teste")
    with pytest.raises(ValueError, match="SHA-256"):
        backup.verify(target)


@pytest.mark.skipif(sys.platform != "darwin", reason="Perfil macOS")
def test_parser_sandbox(monkeypatch, tmp_path):
    canary = tmp_path / "canary"
    canary.write_text("sentinela")

    def probe(args, *_):
        code = """import pathlib,socket,sys
p=pathlib.Path(sys.argv[1])
def denied(fn):
    try: fn()
    except PermissionError: return True
    return False
assert denied(p.read_bytes)
assert denied(lambda: p.write_text("novo"))
assert denied(lambda: socket.socket().bind(("127.0.0.1",0)))
print("ok")
"""
        result = subprocess.run(
            args[:-2] + ["-c", code, str(canary)],
            env=isolation.ENV,
            capture_output=True,
        )
        assert result.returncode == 0 and result.stdout.strip() == b"ok", result.stderr
        return {"result": "ok"}

    monkeypatch.setattr(isolation, "execute", probe)
    assert isolation.extract("x.txt", b"t") == "ok"
    assert canary.read_text() == "sentinela"
