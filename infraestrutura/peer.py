"""Dois serviços isolados. Cada imagem aceita somente uma função em socket local."""

import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import threading
import time

SERVICES = {
    "parser": (["/app/server/parser.py", "/app/server"], 6_000_000, 12, 2),
    "model": (["/app/server/local_model/runtime.py", "--run"], 200_000, 150, 1),
}
MAX_REPLY = 1_500_000
ENV = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "HOME": "/tmp",
    "TMPDIR": "/tmp",
    "HF_HOME": "/tmp/hf",
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "HF_HUB_DISABLE_UPDATE_CHECK": "1",
    "TOKENIZERS_PARALLELISM": "false",
    "DO_NOT_TRACK": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
}


def read_exact(conn, size, end):
    data = bytearray()
    while len(data) < size:
        conn.settimeout(max(0.01, end - time.monotonic()))
        chunk = conn.recv(min(65536, size - len(data)))
        if not chunk or time.monotonic() > end:
            raise EOFError
        data.extend(chunk)
    return bytes(data)


def process(conn, command, limit, timeout):
    end = time.monotonic() + 5
    size = int.from_bytes(read_exact(conn, 4, end), "big")
    if not 0 < size <= limit:
        return
    payload = read_exact(conn, size, end)
    end = time.monotonic() + timeout
    with subprocess.Popen(
        [sys.executable, "-IB", *command],
        env=ENV,
        cwd="/app",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as proc:
        try:
            while True:
                try:
                    result, _ = proc.communicate(payload, timeout=0.18)
                    break
                except subprocess.TimeoutExpired:
                    payload = None
                    # Qualquer outro byte ou fechamento do cliente cancela a tarefa.
                    if select.select([conn], [], [], 0)[0] or time.monotonic() >= end:
                        return
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if proc.returncode == 0 and 0 < len(result) <= MAX_REPLY:
        conn.settimeout(2)
        conn.sendall(len(result).to_bytes(4, "big") + result)


def handle(conn, limit, service):
    try:
        with conn:
            process(conn, *service)
    except (OSError, EOFError, subprocess.SubprocessError):
        pass
    finally:
        limit.release()


def verify_model():
    try:
        status = subprocess.run(
            [sys.executable, "-IB", SERVICES["model"][0][0], "--verify"],
            env=ENV,
            cwd="/app",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=55,
            check=False,
        ).returncode
    except (OSError, subprocess.TimeoutExpired):
        status = 1
    if status:
        raise SystemExit(
            "Modelo local indisponível. Confira os pesos homologados e os recursos do Docker."
        )


def main(name):
    command, size, seconds, workers = SERVICES[name]
    os.umask(0o077)
    path = Path("/run/moki") / (name + ".sock")
    if path.is_socket():
        path.unlink()
    if name == "model":
        verify_model()
    limit = threading.BoundedSemaphore(workers)
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(path))
        listener.listen(4)
        while True:
            conn, _ = listener.accept()
            if not limit.acquire(blocking=False):
                conn.close()
                continue
            threading.Thread(
                target=handle,
                args=(conn, limit, (command, size, seconds)),
                daemon=True,
            ).start()


if __name__ == "__main__":
    main(sys.argv[1])
