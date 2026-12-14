"""Prova fim a fim de reinício do servidor. Execute só em cópia descartável vazia."""

from contextlib import closing
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import access
from server.db import DB, transaction
from server.runtime import control

if (
    ROOT == Path.home() / "Desktop" / "Moki"
    or control()
    or not (ROOT / ".ensaio-isolado").is_file()
):
    raise SystemExit(
        "Este teste exige uma instalação separada de avaliação, sem serviço em execução."
    )
if DB.exists():
    with transaction(DB) as db:
        assert not db.execute("select id from projects").fetchone(), "Use uma base vazia."

base = "http://" + access.ADDRESS


def run(cmd, *options):
    subprocess.run([ROOT / "scripts" / (cmd + ".sh"), *options], cwd=ROOT, check=True)


def start():
    run("iniciar", "--sem-abrir")
    client = httpx.Client(
        base_url=base + access.PREFIX + "/",
        headers={"X-Moki": "1", "Origin": base},
        trust_env=False,
    )
    assert client.get("state").status_code == 401
    assert client.post("session", json={"token": access.ticket(DB)}).is_success
    state = client.get("state").json()
    assert not state["models"]["openai"]
    return client


def main():
    with closing(start()) as c:
        pid = c.post("demo", json={}).json()["id"]
        path = "projects/" + pid
        oid = c.get(path).json()["operations"][0]["id"]
        for _ in range(30):
            op = c.get(path).json()["operations"][0]
            if op["steps"][1]["status"] == "completed":
                break
            time.sleep(0.1)
        assert op["status"] == "running" and op["steps"][1]["status"] == "completed"
        assert c.post(path + "/operations/" + oid + "/pause", json={}).is_success
        initial = c.get(path).json()
        assert initial["evidence"]
        print("Etapa de análise 1 salva.", len(initial["evidence"]), "registros.")
    run("encerrar")
    with closing(start()) as c:
        w = c.get(path).json()
        assert w["operations"][0]["status"] == "paused" and w["evidence"] == initial["evidence"]
        assert c.post(path + "/operations/" + oid + "/resume", json={}).is_success
    run("encerrar")
    with closing(start()) as c:
        for _ in range(60):
            w = c.get(path).json()
            if w["reports"]:
                break
            time.sleep(0.2)
        assert w["operations"][0]["status"] == "completed"
        assert len(w["reports"]) == 1 and len(w["evidence"]) > len(initial["evidence"])
        assert len({x["sha256"] for x in w["evidence"]}) == len(w["evidence"])
        assert c.get("state").json()["budget"]["calls"] == 0
        print(
            "Dois reinícios verificados.",
            len(w["evidence"]),
            "registros distintos e um relatório.",
        )
    run("backup")


try:
    main()
finally:
    if control():
        run("encerrar")
