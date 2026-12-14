"""Supervisor de um único servidor e worker. Controle por socket privado, sem SSH."""

import fcntl
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import uvicorn

from . import models, operations
from .access import ADDRESS, ticket
from .api import create_app
from .isolation import CONTAINER
from .db import DATA, DB, ROOT

SOCK = DATA / "control.sock"
URL = f"http://{ADDRESS}/moki/"


def _reserve_server(fd=None):
    """O lançador transfere o descritor travado ao filho, inclusive durante o boot."""
    path = DATA / "server.lock"
    lock = path.open("a") if fd is None else os.fdopen(fd, "a")
    try:
        if fd is not None:
            os.set_inheritable(fd, False)
            if not os.path.samestat(os.fstat(fd), path.stat()):
                raise RuntimeError("Descritor de instância inválido.")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    except BaseException:
        lock.close()
        raise
    return lock


def _supervise(server, finished, ready):
    worker = None
    next_spawn = 0
    try:
        while not finished.is_set() and not server.should_exit:
            if worker is not None and worker.poll() is not None:
                ready.clear()
                worker.stdin.close()
                worker = None
            if worker is None and time.monotonic() >= next_spawn:
                models.reconcile_worker(DB)
                if finished.is_set() or server.should_exit:
                    return
                worker = subprocess.Popen(
                    [sys.executable, "-B", "-m", "server.runtime", "worker"],
                    cwd=ROOT,
                    stdin=subprocess.PIPE,
                )
                next_spawn = time.monotonic() + 3
                ready.set()
            finished.wait(0.25)
    finally:
        ready.clear()
        server.should_exit = True
        if worker is not None:
            if worker.poll() is None:
                worker.terminate()
            try:
                worker.wait(timeout=4)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
            finally:
                worker.stdin.close()


def _listen(ctl, server, finished, ready):
    """O socket continua atendendo durante a recuperação e a espera entre tentativas."""
    try:
        while not finished.is_set():
            try:
                conn, _ = ctl.accept()
            except TimeoutError:
                continue
            with conn:
                try:
                    conn.settimeout(1)
                    if conn.recv(16) == b"stop":
                        server.should_exit = True
                    if server.should_exit:
                        conn.sendall(b"stopping")
                    elif server.started and ready.is_set():
                        conn.sendall(b"ready")
                    else:
                        conn.sendall(b"waiting")
                except OSError:
                    continue
    finally:
        server.should_exit = True


def run():
    fd = os.environ.pop("MOKI_LOCK_FD", None)
    lock = _reserve_server(int(fd) if fd is not None else None)
    if lock is None:
        raise SystemExit("O Moki já possui uma instância ativa.")
    with lock, socket.socket() as http, socket.socket(socket.AF_UNIX) as ctl:
        http.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        http.bind(("0.0.0.0", 8766) if CONTAINER else ("127.0.0.1", 8765))
        app = create_app()
        models.reconcile(DB)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                access_log=False,
                log_level="critical",
                proxy_headers=False,
                server_header=False,
                timeout_graceful_shutdown=8,
                limit_concurrency=64,
                ws="none",
            )
        )
        SOCK.unlink(missing_ok=True)
        ctl.bind(str(SOCK))
        os.chmod(SOCK, 0o600)
        ctl.listen(8)
        ctl.settimeout(0.25)
        finished = threading.Event()
        ready = threading.Event()
        supervisor = threading.Thread(
            target=_supervise, args=(server, finished, ready), daemon=True
        )
        listener = threading.Thread(
            target=_listen, args=(ctl, server, finished, ready), daemon=True
        )
        listener.start()
        supervisor.start()
        try:
            server.run(sockets=[http])
        finally:
            finished.set()
            supervisor.join(10)
            listener.join(2)
            SOCK.unlink(missing_ok=True)
            (DATA / "login").unlink(missing_ok=True)


def control(command=b"status"):
    """None indica ausência confirmada, inclusive do lock de inicialização."""
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(1)
        try:
            sock.connect(str(SOCK))
            sock.sendall(command)
            reply = sock.recv(24)
            return reply if reply in (b"ready", b"stopping") else b"waiting"
        except (FileNotFoundError, ConnectionRefusedError):
            if not DATA.exists():
                return None
            lock = _reserve_server()
            if lock is None:
                return b"waiting"
            lock.close()
            return None
        except (TimeoutError, ConnectionError, BlockingIOError):
            return b"waiting"


def _launch():
    lock = _reserve_server()
    if lock is None:
        return False
    # flock permanece ativo enquanto o processo filho conservar o descritor.
    with lock:
        subprocess.Popen(
            [sys.executable, "-B", "-m", "server.runtime", "serve"],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            pass_fds=(lock.fileno(),),
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(Path.home()),
                "LANG": "en_US.UTF-8",
                "TMPDIR": str(ROOT / ".local/tmp"),
                "MOKI_LOCK_FD": str(lock.fileno()),
            },
        )
    return True


def start(show):
    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Execute ./scripts/instalar.sh antes de iniciar.")
    deadline = time.monotonic() + 12
    launched = False
    while time.monotonic() < deadline:
        state = control()
        if state == b"ready":
            break
        if state == b"stopping":
            raise SystemExit("Encerramento em andamento. Aguarde e abra o Moki novamente.")
        if state is None and not launched:
            launched = _launch()
        time.sleep(0.1)
    else:
        raise SystemExit("Não foi possível iniciar. Confira o banco, o build e a porta 8765.")
    if show:
        # A URL temporária chega ao LaunchServices pela entrada padrão, sem argumento secreto.
        opened = subprocess.run(
            [ROOT / ".local/open"],
            input=(URL + "#token=" + ticket(DB)).encode(),
            capture_output=True,
        )
        if opened.returncode:
            raise SystemExit("O navegador não abriu. Execute iniciar.sh em sua sessão gráfica.")
    print("Moki em " + URL)


def stop():
    deadline = time.monotonic() + 20
    acknowledged = False
    pending = False
    while time.monotonic() < deadline:
        state = control(b"status" if acknowledged else b"stop")
        if state is None:
            print("Moki encerrado. Dados preservados." if pending else "Moki já está parado.")
            return
        pending = True
        if state == b"stopping":
            acknowledged = True
        time.sleep(0.1)
    raise SystemExit("Encerramento pendente. Confira atividades em andamento.")


def _stop_worker(*_):
    # Permitir que os blocos finally encerrem parsers ou o modelo em execução.
    raise SystemExit(0)


def main():
    os.umask(0o077)
    if DATA.is_symlink():
        raise SystemExit("Caminho de dados inválido.")
    DATA.mkdir(mode=0o700, exist_ok=True)
    if not CONTAINER:
        (ROOT / ".local/tmp").mkdir(parents=True, exist_ok=True, mode=0o700)
    action = sys.argv[1:]
    if action == ["serve"]:
        run()
    elif action == ["worker"]:
        signal.signal(signal.SIGTERM, _stop_worker)

        def watch():
            if not os.read(0, 1):
                os.kill(os.getpid(), signal.SIGTERM)

        threading.Thread(target=watch, daemon=True).start()
        operations.work()
    elif action in (["start"], ["start", "--sem-abrir"]):
        start(len(action) == 1)
    elif action == ["stop"]:
        stop()
    elif action == ["status"]:
        state = control()
        labels = {
            None: "Parado",
            b"ready": URL,
            b"stopping": "Encerramento em andamento.",
            b"waiting": "Iniciando ou recuperando o worker.",
        }
        print(labels[state])
    else:
        raise SystemExit("Use iniciar.sh, encerrar.sh ou status.sh.")


if __name__ == "__main__":
    main()
