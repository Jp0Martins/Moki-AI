import base64
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from .db import ROOT, Problem, encode

CONTAINER = (
    sys.platform == "linux" and os.getenv("MOKI_CONTAINER") == "1" and ROOT == Path("/app")
)
SOCKETS = {"model": Path("/run/model/model.sock"), "parser": Path("/run/parser/parser.sock")}
ENV = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8"}


def execute(args, request, timeout, cancelled=None, rss_mb=None):
    deadline = time.monotonic() + timeout
    payload = encode(request).encode()
    with subprocess.Popen(
        args,
        cwd=ROOT,
        env=ENV,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as proc:
        try:
            while True:
                try:
                    raw, _ = proc.communicate(payload, timeout=0.18)
                    break
                except subprocess.TimeoutExpired:
                    payload = None
                    if cancelled and cancelled():
                        raise Problem(409, "Execução interrompida.")
                    if time.monotonic() > deadline:
                        raise Problem(504, "Tempo de execução excedido.")
                    if rss_mb:
                        rss = subprocess.run(
                            ["/bin/ps", "-o", "rss=", "-p", str(proc.pid)],
                            capture_output=True,
                            timeout=2,
                            env=ENV,
                        ).stdout.strip()
                        if rss.isdigit() and int(rss) > rss_mb * 1024:
                            raise Problem(413, "Limite de memória excedido.")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if proc.returncode or len(raw) > 1_500_000:
            raise Problem(
                422,
                "Processo interrompido ou indisponível. Confira a instalação e os limites.",
            )
        try:
            return json.loads(raw)
        except ValueError:
            raise Problem(502, "Resposta de processo inválida.") from None


def peer(service, request, seconds, cancelled=None):
    """A imagem da API não executa o modelo nem interpretadores de documento."""
    if not CONTAINER or service not in SOCKETS:
        raise Problem(503, "Serviço isolado indisponível.")
    raw = encode(request).encode()
    if not 0 < len(raw) <= (6_000_000 if service == "parser" else 200_000):
        raise Problem(413, "Entrada acima do limite do serviço isolado.")
    deadline = time.monotonic() + seconds

    def read_exact(conn, size):
        data = bytearray()
        while len(data) < size:
            if time.monotonic() >= deadline:
                raise Problem(504, "Tempo de execução excedido.")
            if cancelled and cancelled():
                raise Problem(409, "Execução interrompida.")
            try:
                chunk = conn.recv(min(65536, size - len(data)))
            except TimeoutError:
                continue
            if not chunk:
                raise EOFError()
            data.extend(chunk)
        return bytes(data)

    try:
        if cancelled and cancelled():
            raise Problem(409, "Execução interrompida.")
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(3)
            conn.connect(str(SOCKETS[service]))
            conn.sendall(len(raw).to_bytes(4, "big") + raw)
            conn.settimeout(0.18)
            size = int.from_bytes(read_exact(conn, 4), "big")
            if not 0 < size <= 1_500_000:
                raise ValueError()
            response = json.loads(read_exact(conn, size))
            if time.monotonic() >= deadline:
                raise Problem(504, "Tempo de execução excedido.")
            if cancelled and cancelled():
                raise Problem(409, "Execução interrompida.")
            if type(response) is not dict:
                raise ValueError()
            return response
    except (OSError, ValueError, RecursionError, EOFError):
        raise Problem(
            503,
            "O serviço isolado está indisponível ou recusou a entrada. Revise os limites e a instalação.",
        ) from None


def parse(action, cancelled=None, **payload):
    if CONTAINER:
        out = peer("parser", {"action": action, **payload}, 15, cancelled)
        if "error" in out:
            raise Problem(422, out["error"])
        return out["result"]

    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise Problem(503, "Isolamento de arquivos requer o ambiente homologado do Mac.")
    python = Path(sys.executable)
    code = ROOT / "server"
    cmd = [
        "/usr/bin/sandbox-exec",
        "-D",
        f"EXE={python.resolve()}",
        "-D",
        f"VENV={Path(sys.prefix).resolve()}",
        "-D",
        f"PYTHON={Path(sys.base_prefix).resolve()}",
        "-D",
        f"CODE={code}",
        "-f",
        str(code / "parser.sb"),
        str(python),
        "-IB",
        str(code / "parser.py"),
        str(code),
    ]
    out = execute(cmd, {"action": action, **payload}, 12, cancelled, 384)
    if "error" in out:
        raise Problem(422, out["error"])
    return out["result"]


def extract(name, data, cancelled=None):
    return parse("extract", cancelled, name=name, data=base64.b64encode(data).decode())
