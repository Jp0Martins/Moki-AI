"""Servidor efêmero para Playwright. Emite um ingresso apenas pelo pipe do runner."""

import contextlib
import multiprocessing
import os
import socket
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

# A suíte e a galeria padrão não podem acionar fontes de rede.
if os.environ.get("MOKI_PUBLIC_TRIAL") != "1":
    os.environ["MOKI_BLOCK_PUBLIC"] = "1"
    os.environ.setdefault("MOKI_INTEL_REPLAY", "sintetico")
os.environ.setdefault("MOKI_TEST_SEED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import uvicorn

from server.access import ticket
from server.api import create_app
from server.operations import work


def main():
    os.umask(0o077)
    if sys.stdout.isatty():
        raise SystemExit("Somente pelo runner de testes.")
    keep = os.environ.get("MOKI_ENSAIO_DIR", "")
    if keep:
        # Ensaio público com reinício: base descartável persistente, sempre dentro de .local/ensaio-osint.
        folder = (ROOT / keep).resolve()
        if os.environ.get("MOKI_PUBLIC_TRIAL") != "1" or not folder.is_relative_to(ROOT / ".local" / "ensaio-osint"):
            raise SystemExit("Diretório de ensaio inválido.")
        folder.mkdir(parents=True, exist_ok=True)
        holder = contextlib.nullcontext(str(folder))
    else:
        holder = tempfile.TemporaryDirectory(prefix="browser-", dir=ROOT / ".local")
    with holder as temp:
        db = Path(temp) / "isolado.sqlite"
        build = ROOT / "web/dist"
        if os.environ.get("MOKI_TEST_FRONTEND") == "preview-ui":
            build = ROOT / ".local/preview-ui"
        elif os.environ.get("MOKI_TEST_FRONTEND") == "preview-biblioteca":
            build = ROOT / ".local/preview-biblioteca"
        frontend = shutil.copytree(build, Path(temp) / "dist", dirs_exist_ok=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            addr = f"127.0.0.1:{port}"
            server = uvicorn.Server(
                uvicorn.Config(
                    create_app(db, addr, frontend),
                    log_level="critical",
                    access_log=False,
                    proxy_headers=False,
                    timeout_graceful_shutdown=2,
                )
            )
            worker = multiprocessing.Process(target=work, args=(db,), daemon=True)
            worker.start()

            def control():
                while not server.started:
                    time.sleep(0.05)
                while True:
                    print(f"http://{addr}/moki/#token=" + ticket(db), flush=True)
                    if sys.stdin.readline().strip() != "new":
                        server.should_exit = True
                        return

            threading.Thread(target=control, daemon=True).start()
            try:
                server.run(sockets=[s])
            finally:
                worker.terminate()
                worker.join(4)


if __name__ == "__main__":
    main()
