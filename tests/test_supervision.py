"""Controle local e backups em isolamento. Nenhum servidor HTTP ou modelo é iniciado."""

import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from server import backup, runtime
from server.db import initialize


@pytest.fixture
def instance(tmp_path, monkeypatch):
    # O limite do endereço AF_UNIX no Mac pode ser menor que o caminho do pytest.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    monkeypatch.setattr(runtime, "DATA", tmp_path)
    monkeypatch.setattr(runtime, "DB", tmp_path / "fixture.sqlite3")
    monkeypatch.setattr(runtime, "SOCK", Path("ctl.sock"))
    index = tmp_path / "web/dist/index.html"
    index.parent.mkdir(parents=True)
    index.touch()
    return tmp_path


def test_control_serves_during_worker_recovery(instance, monkeypatch):
    server = SimpleNamespace(started=True, should_exit=False)
    entered, release = threading.Event(), threading.Event()
    finished, ready = threading.Event(), threading.Event()
    spawned = []

    def recover(path):
        assert path == instance / "fixture.sqlite3"
        entered.set()
        assert release.wait(5)

    monkeypatch.setattr(runtime.models, "reconcile_worker", recover)
    monkeypatch.setattr(runtime, "subprocess", SimpleNamespace(Popen=spawned.append))
    with socket.socket(socket.AF_UNIX) as ctl:
        ctl.bind(str(runtime.SOCK))
        ctl.listen(4)
        ctl.settimeout(0.05)
        listener = threading.Thread(target=runtime._listen, args=(ctl, server, finished, ready))
        supervisor = threading.Thread(target=runtime._supervise, args=(server, finished, ready))
        listener.start()
        supervisor.start()
        try:
            assert entered.wait(3)
            assert runtime.control() == b"waiting"
            assert runtime.control(b"stop") == b"stopping"
            assert server.should_exit
        finally:
            release.set()
            finished.set()
            supervisor.join(3)
            listener.join(3)
        assert not listener.is_alive() and not supervisor.is_alive() and not spawned


def test_inherited_lock_blocks_duplicate_launch(instance, monkeypatch):
    # O filho de prova só recebe o lock e espera pelo fechamento do stdin.
    source = (
        "import fcntl,os,sys\n"
        "fd=int(os.environ['MOKI_LOCK_FD'])\n"
        "fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)\n"
        "sys.stdin.read()\n"
    )
    real_popen = subprocess.Popen
    children = []

    def spawn(argv, **options):
        assert argv[-1] == "serve"
        assert options["cwd"] == instance
        assert options["pass_fds"] == (int(options["env"]["MOKI_LOCK_FD"]),)
        child = real_popen(
            [sys.executable, "-IB", "-c", source],
            stdin=subprocess.PIPE,
            pass_fds=options["pass_fds"],
            env=options["env"],
        )
        children.append(child)
        return child

    original_control = runtime.control
    responses = iter([None, b"ready", None, b"ready"])
    monkeypatch.setattr(runtime, "control", lambda: next(responses))
    monkeypatch.setattr(runtime.subprocess, "Popen", spawn)
    try:
        runtime.start(show=False)
        assert original_control() == b"waiting"
        runtime.start(show=False)
        assert len(children) == 1
    finally:
        for child in children:
            child.communicate(timeout=5)
            assert child.returncode == 0
    assert original_control() is None


def test_boot_lock_descriptor_validation(instance):
    with runtime._reserve_server() as lock:
        with runtime._reserve_server(os.dup(lock.fileno())) as inherited:
            assert not os.get_inheritable(inherited.fileno())
            assert runtime._reserve_server() is None
    with (instance / "other").open("a") as other:
        with pytest.raises(RuntimeError, match="Descritor"):
            runtime._reserve_server(os.dup(other.fileno()))


@pytest.mark.parametrize(
    "error", [TimeoutError(), ConnectionResetError(), BrokenPipeError(), ConnectionAbortedError()]
)
def test_control_transient_errors_are_not_proof_of_exit(instance, monkeypatch, error):
    class Connection(socket.socket):
        def connect(self, *_):
            raise error

    fake = SimpleNamespace(socket=Connection, AF_UNIX=socket.AF_UNIX)
    monkeypatch.setattr(runtime, "socket", fake)
    assert runtime.control() == b"waiting"


def test_stop_retries_until_confirmed_and_times_out(instance, monkeypatch, capsys):
    calls = []
    states = iter([b"waiting", b"stopping", b"waiting", None])
    clock = [0]

    def advance(_):
        clock[0] += 1

    timer = SimpleNamespace(monotonic=lambda: clock[0], sleep=advance)
    monkeypatch.setattr(runtime, "time", timer)

    def check(command):
        calls.append(command)
        return next(states, b"waiting")

    monkeypatch.setattr(runtime, "control", check)
    runtime.stop()
    assert calls == [b"stop", b"stop", b"status", b"status"]
    assert "encerrado" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="pendente"):
        runtime.stop()


@pytest.fixture
def snapshot(tmp_path):
    source = tmp_path / "synthetic.sqlite3"
    initialize(source)
    folder = tmp_path / "copies"
    folder.mkdir()
    return source, folder


def test_backup_checks_restore_and_publishes_checksum_first(snapshot, monkeypatch):
    source, folder = snapshot
    verify = backup.verify
    link = os.link
    order = []

    def inspect(path):
        assert path.parent.parent == folder
        assert not list(folder.glob("moki-*"))
        result = verify(path)
        order.append("verified")
        return result

    def publish(src, dest):
        if dest.suffix == ".sqlite3":
            assert dest.with_suffix(".sha256").is_file()
            assert not dest.exists()
        order.append(dest.suffix)
        link(src, dest)

    monkeypatch.setattr(backup, "verify", inspect)
    monkeypatch.setattr(backup.os, "link", publish)
    target, counts = backup.create(source, folder)
    assert order == ["verified", ".sha256", ".sqlite3"]
    assert verify(target) == counts
    assert set(folder.iterdir()) == {target, target.with_suffix(".sha256")}
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in folder.iterdir())


@pytest.mark.parametrize("failure", ["verify", "publish"])
def test_interrupted_backup_preserves_previous_copy(snapshot, monkeypatch, failure):
    source, folder = snapshot
    previous, _ = backup.create(source, folder)
    before = {p: p.read_bytes() for p in folder.iterdir()}
    link, verify = os.link, backup.verify

    def crash(*_):
        raise OSError("Interrupção simulada")

    if failure == "verify":
        monkeypatch.setattr(backup, "verify", crash)
    else:

        def publish(src, dest):
            if dest.suffix == ".sqlite3":
                crash()
            link(src, dest)

        monkeypatch.setattr(backup.os, "link", publish)
    with pytest.raises(OSError, match="simulada"):
        backup.create(source, folder)
    assert {p: p.read_bytes() for p in folder.iterdir()} == before
    assert verify(previous)["documents"] == 0


@pytest.mark.parametrize("existing", [".sqlite3", ".sha256"])
def test_backup_collision_during_publish_never_overwrites(snapshot, monkeypatch, existing):
    source, folder = snapshot
    link = os.link

    def publish(src, dest):
        if dest.suffix == existing:
            dest.write_bytes(b"preexistente")
        link(src, dest)

    monkeypatch.setattr(backup.os, "link", publish)
    with pytest.raises(FileExistsError):
        backup.create(source, folder)
    (remaining,) = folder.iterdir()
    assert remaining.suffix == existing and remaining.read_bytes() == b"preexistente"


def test_interrupt_after_publication_keeps_valid_pair(snapshot, monkeypatch):
    source, folder = snapshot
    link = os.link

    def publish(src, dest):
        link(src, dest)
        if dest.suffix == ".sqlite3":
            raise KeyboardInterrupt

    monkeypatch.setattr(backup.os, "link", publish)
    with pytest.raises(KeyboardInterrupt):
        backup.create(source, folder)
    (target,) = folder.glob("moki-*.sqlite3")
    assert backup.verify(target)["documents"] == 0


def test_launcher_retries_lock_contention_without_spawning_twice(instance, monkeypatch):
    states = iter([None, b"waiting", None, None, b"ready"])
    attempts = []

    def launch():
        attempts.append(True)
        return len(attempts) == 2

    monkeypatch.setattr(runtime, "_launch", launch)
    monkeypatch.setattr(runtime, "control", lambda: next(states))
    timer = SimpleNamespace(monotonic=lambda: 0, sleep=lambda _: None)
    monkeypatch.setattr(runtime, "time", timer)
    runtime.start(show=False)
    assert len(attempts) == 2


@pytest.mark.parametrize("slow", [True, False])
def test_supervisor_stops_worker_and_falls_back_only_after_timeout(instance, monkeypatch, slow):
    server = SimpleNamespace(should_exit=False)
    finished, ready = threading.Event(), threading.Event()
    events = []

    class Worker:
        stdin = SimpleNamespace(close=lambda: events.append("closed"))

        def poll(self):
            return None

        def terminate(self):
            events.append("terminate")

        def wait(self, timeout=None):
            events.append("wait")
            if timeout and slow:
                raise subprocess.TimeoutExpired("fixture", timeout)

        def kill(self):
            events.append("kill")

    def spawn(*args, **kwargs):
        finished.set()
        return Worker()

    monkeypatch.setattr(runtime.models, "reconcile_worker", lambda path: None)
    monkeypatch.setattr(runtime.subprocess, "Popen", spawn)
    runtime._supervise(server, finished, ready)
    assert server.should_exit and not ready.is_set()
    assert events == ["terminate", "wait"] + (["kill", "wait"] if slow else []) + ["closed"]


def test_clean_install_before_first_start(instance, monkeypatch):
    monkeypatch.setattr(runtime, "DATA", instance / "inexistente")
    assert runtime.control() is None
    assert not runtime.DATA.exists()
