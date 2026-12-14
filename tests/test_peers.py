"""IPC local e backup do perfil isolado. Sem Docker, rede IP, modelo ou dados reais."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
import runpy
import socket
import sqlite3
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from infraestrutura import container, peer as service, recuperar
from server import backup, db, isolation

PRIVATE = "MARCADOR-SINTETICO-8402"
LIMITS = {"parser": 6_000_000, "model": 200_000}


def frame(raw):
    return len(raw).to_bytes(4, "big") + raw


class Wire:
    """Conexão simulada. Permite separar o cabeçalho do corpo em qualquer byte."""

    def __init__(self, raw, *, step=65536, timeouts=0):
        self.stream = BytesIO(raw)
        self.step = step
        self.timeouts = timeouts
        self.sent = b""
        self.path = None
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.closed = True

    def settimeout(self, value):
        assert value > 0

    def connect(self, path):
        self.path = path

    def recv(self, n):
        assert n <= 65536
        if self.timeouts:
            self.timeouts -= 1
            raise TimeoutError()
        return self.stream.read(min(n, self.step))

    def sendall(self, payload):
        self.sent += payload


def mock_client(monkeypatch, wire):
    monkeypatch.setattr(isolation, "CONTAINER", True)
    monkeypatch.setattr(
        isolation, "socket", SimpleNamespace(AF_UNIX=socket.AF_UNIX, socket=lambda _: wire)
    )


def handle(wire, name="model"):
    slot = threading.BoundedSemaphore(1)
    assert slot.acquire(False)
    service.handle(wire, slot, service.SERVICES[name][:3])
    assert wire.closed and slot.acquire(False)


@pytest.mark.parametrize("name", ["model", "parser"])
def test_round_trip_uses_only_fixed_command_and_clean_environment(
    tmp_path, monkeypatch, capfd, name
):
    # Caminho relativo para respeitar o limite de AF_UNIX do Mac.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MOKI_TEST_SENTINEL", PRIVATE)
    monkeypatch.setattr(isolation, "CONTAINER", True)
    endpoint = Path(name + ".sock")
    monkeypatch.setattr(isolation, "SOCKETS", {name: endpoint})
    command, size, seconds, _ = service.SERVICES[name]
    assert size == LIMITS[name]
    expected = {
        "parser": ["/app/server/parser.py", "/app/server"],
        "model": ["/app/server/local_model/runtime.py", "--run"],
    }
    assert command == expected[name]
    child = """
import json, os, sys
raw = sys.stdin.buffer.read()
payload = json.loads(raw)
sys.stderr.write(payload['private'])
print(json.dumps({'result':'Leitura íntegra','size':len(raw),
                  'inherited':'MOKI_TEST_SENTINEL' in os.environ}, ensure_ascii=False))
"""
    popen = subprocess.Popen

    def launch(args, **opts):
        assert args == [sys.executable, "-IB", *expected[name]]
        assert opts["cwd"] == "/app" and opts["start_new_session"]
        assert opts["stderr"] == subprocess.DEVNULL and opts["env"]["HF_HUB_OFFLINE"] == "1"
        assert not any(k.startswith(("OPENAI_", "AWS_")) for k in opts["env"])
        opts["cwd"] = tmp_path
        return popen([sys.executable, "-IB", "-c", child], **opts)

    monkeypatch.setattr(service.subprocess, "Popen", launch)
    slot = threading.BoundedSemaphore(1)
    assert slot.acquire(False)
    with socket.socket(socket.AF_UNIX) as listener, ThreadPoolExecutor(1) as pool:
        listener.bind(str(endpoint))
        listener.settimeout(3)
        listener.listen(1)

        def receive():
            conn, _ = listener.accept()
            service.handle(conn, slot, (command, size, seconds))

        done = pool.submit(receive)
        request = {"private": PRIVATE, "title": "Análise de água", "command": "ignorado"}
        reply = isolation.peer(name, request, 5)
        done.result(timeout=3)
    assert slot.acquire(False)
    assert reply == {
        "result": "Leitura íntegra",
        "size": len(db.encode(request).encode()),
        "inherited": False,
    }
    assert PRIVATE not in repr(capfd.readouterr())


@pytest.mark.parametrize("name", LIMITS)
def test_client_counts_utf8_bytes_and_checks_limit_before_connect(monkeypatch, name):
    limit = LIMITS[name]
    empty = {"text": "ação"}
    request = {"text": "ação" + "a" * (limit - len(db.encode(empty).encode()))}
    wire = Wire(frame(b'{"ok":true}'), step=1, timeouts=1)
    mock_client(monkeypatch, wire)
    assert isolation.peer(name, request, 5) == {"ok": True}
    assert wire.path == f"/run/{name}/{name}.sock" and wire.closed
    assert int.from_bytes(wire.sent[:4], "big") == len(wire.sent) - 4 == limit
    wire = Wire(b"")
    mock_client(monkeypatch, wire)
    request["text"] += "a"
    with pytest.raises(db.Problem) as error:
        isolation.peer(name, request, 5)
    assert error.value.status == 413 and wire.path is None


@pytest.mark.parametrize(
    "active,name", [(False, "parser"), (True, "other"), (True, "/tmp/model.sock")]
)
def test_no_unknown_socket_or_native_fallback(monkeypatch, active, name):
    wire = Wire(b"")
    mock_client(monkeypatch, wire)
    monkeypatch.setattr(isolation, "CONTAINER", active)
    with pytest.raises(db.Problem) as error:
        isolation.peer(name, {}, 1)
    assert error.value.status == 503 and wire.path is None


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\0\0\0",
        frame(b""),
        (1_500_001).to_bytes(4, "big"),
        frame(b"{}")[:-1],
        frame(b"\xff"),
        frame(b"null"),
        frame(b"[]"),
        frame(PRIVATE.encode()),
        frame((b"[" * 3000) + (b"]" * 3000)),
    ],
)
def test_invalid_response_never_escapes(monkeypatch, data):
    wire = Wire(data, step=3)
    mock_client(monkeypatch, wire)
    with pytest.raises(db.Problem) as error:
        isolation.peer("parser", {"x": PRIVATE}, 2)
    assert error.value.status == 503 and PRIVATE not in str(error.value) and wire.closed


@pytest.mark.parametrize("phase", ["start", "waiting", "last-byte", "expired"])
def test_cancel_or_deadline_including_final_read(monkeypatch, phase):
    raw = frame(b'{"answer":"complete"}')
    wire = Wire(raw, step=1)
    mock_client(monkeypatch, wire)

    def end():
        return wire.stream.tell() == len(raw)

    def cancelled():
        return (
            phase == "start"
            or phase == "waiting"
            and wire.stream.tell() == 5
            or phase == "last-byte"
            and end()
        )

    def clock():
        return 10 if phase == "expired" and end() else 0

    monkeypatch.setattr(isolation, "time", SimpleNamespace(monotonic=clock))
    with pytest.raises(db.Problem) as error:
        isolation.peer("model", {}, 10, cancelled)
    assert error.value.status == (504 if phase == "expired" else 409)
    if phase == "start":
        assert wire.path is None
    else:
        assert wire.closed


@pytest.mark.parametrize("name", LIMITS)
@pytest.mark.parametrize("kind", ["zero", "large", "short-prefix", "short-body", "late"])
def test_server_does_not_launch_on_invalid_or_late_packet(monkeypatch, name, kind):
    invalid = {
        "zero": frame(b""),
        "large": (LIMITS[name] + 1).to_bytes(4, "big"),
        "short-prefix": b"\x00\x01",
        "short-body": frame(PRIVATE.encode())[:-1],
        "late": frame(b"ok"),
    }
    wire = Wire(invalid[kind], step=2)
    if kind == "late":
        monkeypatch.setattr(
            service, "time", SimpleNamespace(monotonic=lambda: 6 if wire.stream.tell() else 0)
        )
    monkeypatch.setattr(
        service.subprocess, "Popen", lambda *a, **kw: pytest.fail("Execução inesperada")
    )
    handle(wire, name)
    assert not wire.sent


@pytest.mark.parametrize(
    "scenario", ["disconnect", "timeout", "failed", "large", "empty", "success"]
)
def test_server_reaps_cancelled_process_and_filters_response(monkeypatch, scenario):
    wire = Wire(frame(PRIVATE.encode()), step=1)
    actions = []
    size = service.MAX_REPLY
    result = {
        "large": b"x" * (size + 1),
        "empty": b"",
        "success": b"x" * size,
    }.get(scenario, PRIVATE.encode())

    class Process:
        returncode = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            assert self.returncode is not None

        def communicate(self, payload, timeout):
            actions.append(payload)
            if len(actions) == 1:
                raise subprocess.TimeoutExpired("teste", timeout)
            self.returncode = 1 if scenario == "failed" else 0
            return result, None

        def poll(self):
            return self.returncode

        def kill(self):
            actions.append("kill")

        def wait(self):
            actions.append("wait")
            self.returncode = -9

    def poll(read, *_):
        return (read if scenario == "disconnect" else [], [], [])

    def clock():
        return 151 if actions and scenario == "timeout" else 0

    monkeypatch.setattr(service, "select", SimpleNamespace(select=poll))
    monkeypatch.setattr(service, "time", SimpleNamespace(monotonic=clock))
    monkeypatch.setattr(service.subprocess, "Popen", lambda *a, **kw: Process())
    handle(wire)
    assert actions[0] == PRIVATE.encode()
    assert actions[1:] == (
        ["kill", "wait"] if scenario in ("disconnect", "timeout") else [None]
    )
    assert wire.sent == (frame(result) if scenario == "success" else b"")


def test_client_accepts_exact_reply_boundary(monkeypatch):
    value = "x" * (1_500_000 - len(b'{"result":""}'))
    payload = db.encode({"result": value}).encode()
    assert len(payload) == service.MAX_REPLY
    wire = Wire(frame(payload))
    mock_client(monkeypatch, wire)
    assert isolation.parse("extract", name="a.txt", data="YQ==") == value
    assert wire.closed and wire.path == "/run/parser/parser.sock"


@pytest.mark.parametrize("name", LIMITS)
def test_failed_start_releases_slot_and_does_not_echo_input(monkeypatch, capfd, name):
    received = []

    def unavailable(*args, **kwargs):
        received.append(True)
        raise OSError(PRIVATE)

    monkeypatch.setattr(service.subprocess, "Popen", unavailable)
    wire = Wire(frame(b"x" * LIMITS[name]))
    handle(wire, name)
    assert received == [True] and not wire.sent
    assert PRIVATE not in repr(capfd.readouterr())


@pytest.mark.parametrize("name,capacity", [("model", 1), ("parser", 2)])
def test_listener_separates_service_paths_and_declines_extra_work(
    monkeypatch, tmp_path, name, capacity
):
    monkeypatch.setattr(service, "verify_model", lambda: None)
    # O ouvinte e as threads são simulados para manter vagas ocupadas sem esperas.
    started, masks = [], []
    incoming = [Wire(b"") for _ in range(capacity + 1)]

    class Listener(Wire):
        def bind(self, path):
            assert Path(path) == tmp_path / (name + ".sock")

        def listen(self, value):
            self.queue = iter(incoming)

        def accept(self):
            return next(self.queue), None

    def spawn(*, target, args, daemon):
        assert daemon and target is service.handle
        return SimpleNamespace(start=lambda: started.append(args))

    listener = Listener(b"")
    monkeypatch.setattr(service, "Path", lambda _: tmp_path)
    monkeypatch.setattr(service, "os", SimpleNamespace(umask=masks.append))
    monkeypatch.setattr(
        service, "socket", SimpleNamespace(AF_UNIX=socket.AF_UNIX, socket=lambda _: listener)
    )
    monkeypatch.setattr(
        service,
        "threading",
        SimpleNamespace(
            BoundedSemaphore=threading.BoundedSemaphore,
            Thread=spawn,
        ),
    )
    with pytest.raises(StopIteration):
        service.main(name)
    assert masks == [0o077]
    assert [args[0] for args in started] == incoming[:capacity]
    assert all(args[2] == service.SERVICES[name][:3] for args in started)
    assert incoming[-1].closed and listener.closed


def snapshot(tmp_path, monkeypatch, *, page=4096, paid=0, damaged=False):
    """Gera no volume de prova um WAL real e exporta pela rotina usada no contêiner."""
    source = tmp_path / "volume" / "origem.sqlite3"
    source.parent.mkdir()
    with closing(sqlite3.connect(source)) as conn:
        conn.execute(f"PRAGMA page_size={page}")
        conn.execute("VACUUM")
    db.initialize(source)
    monkeypatch.setattr(container, "DB", source)
    data = PRIVATE.encode()
    raw = BytesIO()
    monkeypatch.setattr(container, "sys", SimpleNamespace(stdout=SimpleNamespace(buffer=raw)))
    with closing(sqlite3.connect(source)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        conn.execute("INSERT INTO projects(id,name,goal,instructions) VALUES('p','A','B','C')")
        conn.execute(
            "INSERT INTO calls(id,project_id,reservation,state) VALUES('c','p',?,'measured')",
            (paid,),
        )
        conn.execute(
            "INSERT INTO documents(id,project_id,data,text,sha256) VALUES('d','p',?,'texto',?)",
            (data, "errado" if damaged else db.sha(data)),
        )
        conn.commit()
        (source.parent / "login").write_bytes(b"INGRESSO-FICTICIO")
        container.backup()
    assert b"INGRESSO-FICTICIO" not in raw.getvalue()
    return raw.getvalue()


@pytest.mark.parametrize("page", [512, 4096, 65536])
def test_wal_to_verified_copy_only_in_docker_directory(tmp_path, monkeypatch, page):
    data = snapshot(tmp_path, monkeypatch, page=page)
    assert int.from_bytes(data[16:18], "big") == (1 if page == 65536 else page)
    native = tmp_path / "moki.sqlite3"
    native.write_bytes(b"base de prova independente")
    copied = recuperar.receive(BytesIO(data), tmp_path)
    assert native.read_bytes() == b"base de prova independente"
    assert copied.parent == tmp_path / "backups-docker"
    checksum = copied.with_suffix(".sha256")
    assert set(copied.parent.iterdir()) == {copied, checksum}
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in (copied, checksum))
    assert backup.verify(copied) == {
        "projects": 1,
        "documents": 1,
        "operations": 0,
        "evidence": 0,
        "calls": 1,
    }
    with closing(sqlite3.connect(copied.as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("SELECT data FROM documents").fetchone() == (PRIVATE.encode(),)
    assert not list(tmp_path.glob(".docker-*"))


@pytest.mark.parametrize(
    "kind", ["short", "magic", "zero", "small", "odd", "count", "oversize"]
)
def test_rejects_bad_header_before_reading_body(tmp_path, kind):
    head = bytearray(100)
    head[:16] = b"SQLite format 3\0"
    head[16:18] = {"zero": 0, "small": 256, "odd": 1000}.get(kind, 4096).to_bytes(2, "big")
    head[28:32] = {"count": 0, "oversize": 2**30}.get(kind, 2).to_bytes(4, "big")
    if kind == "short":
        head = head[:50]
    if kind == "magic":
        head[0] = 0
    stream = BytesIO(head + PRIVATE.encode())
    with pytest.raises(ValueError):
        recuperar.receive(stream, tmp_path)
    assert stream.tell() <= 100 and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "kind", ["truncated", "extra", "wrong-hash", "paid", "read-error", "link"]
)
def test_bad_stream_never_publishes_or_replaces_existing_copy(tmp_path, monkeypatch, kind):
    data = snapshot(
        tmp_path, monkeypatch, paid=int(kind == "paid"), damaged=kind == "wrong-hash"
    )
    folder = tmp_path / "backups-docker"
    folder.mkdir()
    previous = folder / "anterior.sqlite3"
    previous.write_bytes(b"anterior")
    root = tmp_path
    if kind == "link":
        root = tmp_path / "atalho"
        root.symlink_to(tmp_path, target_is_directory=True)

    class Interrupted(BytesIO):
        def read(self, size=-1):
            if kind == "read-error" and self.tell() >= 100:
                raise OSError(PRIVATE)
            return super().read(size)

    stream = Interrupted({"truncated": data[:-1], "extra": data + b"x"}.get(kind, data))
    with pytest.raises((ValueError, OSError, sqlite3.Error)):
        recuperar.receive(stream, root)
    assert list(folder.iterdir()) == [previous] and previous.read_bytes() == b"anterior"
    assert not list(tmp_path.glob(".docker-*"))


def test_backup_cli_masks_errors_and_private_bytes(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(
        sys, "stdin", SimpleNamespace(isatty=lambda: False, buffer=BytesIO(PRIVATE.encode()))
    )
    initial = os.umask(0o077)
    try:
        with pytest.raises(SystemExit) as error:
            runpy.run_path(recuperar.__file__, run_name="__main__")
    finally:
        os.umask(initial)
    assert "Backup não confirmado" in str(error.value)
    assert PRIVATE not in str(error.value) and PRIVATE not in repr(capfd.readouterr())
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("status", [0, 1, 3, 127])
def test_startup_validates_model_before_the_socket_is_ready(monkeypatch, status):
    def run(args, **options):
        assert args[2:] == ["/app/server/local_model/runtime.py", "--verify"]
        assert options["cwd"] == "/app" and options["timeout"] == 55
        assert options["stdout"] == options["stderr"] == options["stdin"] == subprocess.DEVNULL
        assert options["env"]["HF_HUB_OFFLINE"] == "1"
        return SimpleNamespace(returncode=status)

    monkeypatch.setattr(service.subprocess, "run", run)
    if status:
        with pytest.raises(SystemExit, match="Modelo local indisponível"):
            service.verify_model()
    else:
        service.verify_model()
