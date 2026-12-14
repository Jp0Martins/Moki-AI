#!/usr/bin/env python3
"""Ensaio local descartável da pilha Compose. Nunca atua sobre um projeto informado."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from infraestrutura.recuperar import receive  # noqa: E402
from server.backup import verify  # noqa: E402

BASE = "http://127.0.0.1:8766"
PREFIX = "/moki/api"
MARK = "org.moki.ensaio"
PROJECT = "com.docker.compose.project"
TMP = ROOT / ".local/tmp"
WEIGHTS = ROOT / ".local/model/weights"
BUSY = "A porta 8766 está ocupada. Ensaio cancelado sem alterar a instalação existente."


class Failure(Exception):
    """Texto de erro controlado. Nunca incluir a resposta da API ou do Docker."""


def require(check, message):
    if not check:
        raise Failure(message)


def ok(message):
    print("✓", message, flush=True)


def docker(*args, timeout=25):
    env = {key: os.environ[key] for key in ("HOME", "PATH", "DOCKER_HOST") if key in os.environ}
    env["TMPDIR"] = str(TMP)
    try:
        result = subprocess.run(
            ["./scripts/docker-local.sh", *args], cwd=ROOT, env=env,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Failure("O Docker local não concluiu a etapa dentro do prazo.") from None
    require(result.returncode == 0, "O Docker local recusou a etapa. Confira o daemon e as imagens locais.")
    return result.stdout


def free_port():
    # Também cobre daemons que implementam a publicação sem um processo escutando no host.
    require(not docker("container", "ls", "-q", "--filter", "publish=8766").strip(), BUSY)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", 8766))
            probe.listen(1)
        except OSError:
            raise Failure(BUSY) from None


class Stack:
    def __init__(self, folder, model):
        self.folder = folder
        self.model = model
        self.name = "moki-v2-ensaio-" + secrets.token_hex(8)
        self.owner = secrets.token_hex(16)
        self.roles = {"api", "parser"} | ({"model"} if model else set())
        self.volumes = {"dados", "extracao"} | ({"inferencia"} if model else set())
        self.base = ["compose", "-p", self.name, "-f", "compose.yaml"]
        if model:
            self.base.extend(["-f", "compose.model.yaml"])
        labels = {"labels": {MARK: self.owner}}
        marker = folder / "marcas.json"
        marker.write_text(json.dumps({
            "services": {key: labels for key in self.roles},
            "volumes": {key: labels for key in self.volumes},
            "networks": {"pesquisa": labels},
        }))
        self.base.extend(["-f", str(marker)])
        self.resources = {
            "volume": {self.name + "_" + v for v in self.volumes},
            "network": {self.name + "_pesquisa"},
            "container": {f"{self.name}-{key}-1" for key in self.roles},
        }

    def compose(self, *args, timeout=25):
        return docker(*self.base, *args, timeout=timeout)

    def inventory(self, *, empty=False, complete=False):
        for kind, expected in self.resources.items():
            template = "{{.Names}}" if kind == "container" else "{{.Name}}"
            command = [kind, "ls", "--format", template]
            if kind == "container":
                command.append("-a")

            def matches(*filters):
                args = [x for term in filters for x in ("--filter", term)]
                return set(docker(*command, *args).decode().splitlines())

            named = matches("name=" + self.name)
            scoped = matches("label=" + PROJECT + "=" + self.name)
            if empty:
                require(not named and not scoped, "Já existem recursos com o nome do ensaio.")
                continue
            owned = matches("label=" + MARK + "=" + self.owner)
            require(
                named == scoped == owned and owned <= expected,
                "A identificação dos recursos mudou. Não removi recursos de origem incerta.",
            )
            if complete:
                require(owned == expected, "A pilha de ensaio está incompleta.")

    def prepare(self):
        free_port()
        self.inventory(empty=True)
        if self.model:
            require(
                WEIGHTS.is_dir() and WEIGHTS.resolve() == WEIGHTS and (WEIGHTS.parent / "ready").is_file(),
                "Instale e verifique o modelo local antes de usar --com-modelo.",
            )
        plan = json.loads(self.compose("config", "--format", "json"))
        bad = "O perfil Compose diverge do isolamento esperado. Nenhum serviço foi iniciado."
        require(plan["name"] == self.name and set(plan["services"]) == self.roles, bad)
        for group, key in (("volumes", "volume"), ("networks", "network")):
            require({v["name"] for v in plan[group].values()} == self.resources[key], bad)
            for item in plan[group].values():
                require(not item.get("external") and item["labels"][MARK] == self.owner, bad)
        for role, config in plan["services"].items():
            image = f"moki-v2-{role}:local"
            require(config["image"] == image and config["pull_policy"] == "never", bad)
            docker("image", "inspect", "--format", "{{.Id}}", image)
            require(
                config["labels"][MARK] == self.owner and config["user"] == "10001:10001"
                and config["read_only"] and "ALL" in config["cap_drop"]
                and "no-new-privileges:true" in config["security_opt"] and not config.get("privileged"),
                bad,
            )
            if role == "api":
                port, = config["ports"]
                require((port["host_ip"], port["target"], str(port["published"])) == ("127.0.0.1", 8766, "8766"), bad)
            else:
                require(config["network_mode"] == "none" and not config.get("ports"), bad)
            for mount in config["volumes"]:
                if mount["type"] == "bind":
                    require(
                        role == "model" and mount["source"] == str(WEIGHTS)
                        and mount["target"] == "/app/.local/model/weights"
                        and mount["read_only"] and not mount["bind"]["create_host_path"], bad,
                    )
                else:
                    require(mount["type"] == "volume" and mount["source"] in self.volumes, bad)

    def start(self, recreate=False):
        self.compose(
            "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "120",
            "--force-recreate" if recreate else "--no-recreate", timeout=175,
        )
        self.inventory(complete=True)
        ids = {}
        for role in sorted(self.roles):
            name = f"{self.name}-{role}-1"
            item, = json.loads(docker("container", "inspect", name))
            host, config = item["HostConfig"], item["Config"]
            require(
                item["State"]["Health"]["Status"] == "healthy" and config["User"] == "10001:10001"
                and host["ReadonlyRootfs"] and "ALL" in host["CapDrop"]
                and not host["Privileged"] and host["Memory"] > 0 and host["PidsLimit"] > 0,
                "Um serviço iniciou fora dos limites previstos.",
            )
            if role == "api":
                binding, = item["NetworkSettings"]["Ports"]["8766/tcp"]
                require(binding == {"HostIp": "127.0.0.1", "HostPort": "8766"}, "Publicação local incorreta.")
            else:
                require(host["NetworkMode"] == "none", "Um serviço de processamento tem rede.")
            actual = {v["Destination"]: (v.get("Name"), v["RW"]) for v in item["Mounts"] if v["Type"] != "tmpfs"}
            mounts = {
                "api": {"/app/.data": (self.name + "_dados", True), "/run/parser": (self.name + "_extracao", False)},
                "parser": {"/run/moki": (self.name + "_extracao", True)},
                "model": {"/run/moki": (self.name + "_inferencia", True), "/app/.local/model/weights": (None, False)},
            }
            if self.model:
                mounts["api"]["/run/model"] = (self.name + "_inferencia", False)
            require(actual == mounts[role], "Montagens do serviço fora do escopo do ensaio.")
            check = (
                "import os; from pathlib import Path; "
                "assert os.getuid()==os.getgid()==10001 and os.statvfs('/').f_flag & os.ST_RDONLY; "
                "assert not any(k.startswith('OPENAI_') for k in os.environ); "
                "assert not Path('/var/run/docker.sock').exists(); "
                "assert int(next(s.split()[1] for s in Path('/proc/self/status').read_text().splitlines() "
                "if s.startswith('NoNewPrivs:')))==1"
            )
            if role != "api":
                check += "; assert not Path('/app/.data').exists()"
            self.compose("exec", "-T", role, "python", "-IB", "-c", check)
            ids[role] = item["Id"]
        return ids

    def container(self, action):
        return self.compose("exec", "-T", "api", "python", "-B", "-m", "infraestrutura.container", action)

    def clean(self):
        self.inventory()
        self.compose("down", "--volumes", "--timeout", "25", timeout=100)
        self.inventory(empty=True)
        free_port()


class Session:
    def __init__(self, stack, client):
        self.stack, self.client = stack, client

    def request(self, url, status=200, *, post=False, **payload):
        response = self.client.request(
            "POST" if payload or post else "GET", PREFIX + url, json=payload if payload or post else None,
        )
        require(response.status_code == status, f"A API local retornou HTTP {response.status_code}, esperado {status}.")
        return response.json()

    def login(self):
        self.request("/state", 401)
        link = self.stack.container("open").decode()
        prefix = BASE + "/moki/#token="
        require(link.startswith(prefix) and re.fullmatch(r"[a-zA-Z0-9_-]{43}", link[len(prefix):]), "Ingresso local inválido.")
        token = link[len(prefix):]
        require(self.request("/session", token=token)["ok"], "Falha na autenticação.")
        self.request("/session", 401, token=token)
        state = self.request("/state")
        require(
            state["container"] and state["models"] == {"openai": False, "local": self.stack.model}
            and state["budget"]["blocked_reason"] and not state["budget"]["spent"],
            "Isolamento financeiro ou seleção de modelo incorretos.",
        )
        return state

    def wait(self, project, oid, *, checkpoint=False):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            work = self.request(project)
            op = next(item for item in work["operations"] if item["id"] == oid)
            require(op["status"] in {"queued", "running", "completed"}, "Operação interrompida antes da conclusão.")
            if checkpoint and sum(s["status"] == "completed" for s in op["steps"]) >= 2:
                require(op["status"] != "completed", "A operação concluiu antes da pausa.")
                return work, op
            if op["status"] == "completed":
                require(
                    all(s["status"] == "completed" for s in op["steps"])
                    and sum(r["operation_id"] == oid for r in work["reports"]) == 1,
                    "A conclusão não preservou todas as etapas e um relatório único.",
                )
                return work, op
            time.sleep(0.2)
        raise Failure("A fila não concluiu a operação no prazo.")

    def research(self):
        require(not self.login()["projects"], "A instalação de ensaio não começou vazia.")
        project = "/projects/" + self.request("/demo", post=True)["id"]
        op, = self.request(project)["operations"]
        oid = op["id"]
        self.wait(project, oid, checkpoint=True)
        control = project + "/operations/" + oid
        self.request(control + "/pause", post=True)
        work = self.request(project)
        paused, = work["operations"]
        require(paused["status"] == "paused" and work["evidence"], "A pausa não preservou evidências.")
        marker = "Referência de ensaio " + secrets.token_hex(4)
        self.request(project + "/memory", content=marker)
        other = "/projects/" + self.request("/projects", name="Isolamento", goal="Manter o contexto independente.")["id"]
        did = work["documents"][0]["id"]
        self.request(other + "/documents/" + did, 404)
        require(not self.request(other)["memory"], "A memória atravessou os limites do projeto.")
        self.request(other + "/operations/" + oid + "/resume", 404, post=True)
        conversation = other + "/conversations/" + self.request(other + "/conversations", title="Cálculo")["id"]
        error = self.request(conversation + "/messages", 403, model="openai", content="Teste de bloqueio.")
        require("desativado" in error["detail"] and self.request("/state")["budget"]["calls"] == 0, "Bloqueio pago não confirmado.")
        ok("Ingresso de uso único, bloqueio do provedor pago, projetos isolados e operação pausada.")
        return project, other, conversation, paused, marker, {e["id"] for e in work["evidence"]}

    def resume(self, project, other, conversation, paused, marker, evidence):
        state = self.login()
        require(len(state["projects"]) == 2 and state["resources"]["paused"] == 1, "Estado perdido na recriação.")
        work = self.request(project)
        op, = work["operations"]
        require(op == paused and work["memory"][0]["content"] == marker, "O ponto de retomada mudou.")
        self.request(project + "/operations/" + op["id"] + "/resume", post=True)
        work, _ = self.wait(project, op["id"])
        require(
            evidence <= {e["id"] for e in work["evidence"]}
            and {e["document_id"] for e in work["evidence"] if e["tool"] == "research"} == set(op["document_ids"]),
            "Faltam evidências antes ou depois da retomada.",
        )
        ok("Sessão antiga invalidada, memória e evidências preservadas, pesquisa retomada e concluída.")
        did = next(doc["id"] for doc in work["documents"] if doc["name"] == "headers.json")
        lab = dict(kind="security", goal="Conferir a amostra local", criteria="Registrar quatro controles.", document_ids=[did])
        self.request(project + "/operations", 403, authorized=False, **lab)
        authorized = self.request(project + "/operations", authorized=True, **lab)
        work, _ = self.wait(project, authorized["id"])
        rows = [e for e in work["evidence"] if e["operation_id"] == authorized["id"]]
        require(
            len(rows) == 4 and all(e["tool"] == "headers" and e["document_id"] == did for e in rows)
            and any(e["title"].startswith("Strict-Transport-Security") and e["severity"] == "medium" for e in rows),
            "O laboratório não confirmou os controles do arquivo sintético.",
        )
        ok("Laboratório negado sem autorização e concluído com quatro controles na amostra autorizada.")
        if self.stack.model:
            reply = self.request(
                conversation + "/messages", model="local",
                content="Qual é a porcentagem de 64 em 80? Responda só com o valor e o sinal de porcentagem.",
            )
            require(re.search(r"(?<!\d)80(?:[.,]0+)?\s*(?:%|por cento)", reply["content"], re.I), "Cálculo da IA local divergente.")
            require(self.request(other)["conversations"][0]["messages"][-1]["id"] == reply["id"], "Resposta não persistida.")
            ok("IA local confirmou 80% e a mensagem foi persistida.")

    def public(self, project):
        plan = self.request(
            "/web/plan", question="Quais estudos abordam energia solar?", terms="energia solar",
            providers=["ipea"], project_id=project.split("/")[-1], synthesize=False,
        )
        require(
            plan["terms"] == "energia solar" and plan["providers"] == ["ipea"]
            and not plan["urls"] and not plan["synthesize"], "A pesquisa excederia o escopo permitido.",
        )
        plan.pop("warnings")
        self.request("/web/start", 403, approved=False, **plan)
        oid = self.request("/web/start", approved=True, **plan)["operation_id"]
        _, op = self.wait(project, oid)
        results = op["web"]["results"]
        require(
            results and all(r["provider"] == "ipea" and hashlib.sha256(r["excerpt"].encode()).hexdigest() == r["sha256"] for r in results),
            "A consulta ao Ipea não produziu recortes verificáveis.",
        )
        saved = self.request(project + "/web/" + oid + "/sources/" + results[0]["id"] + "/save", post=True)
        require(saved["document_id"] and saved["evidence_id"], "Recorte não preservado como evidência.")
        ok(f"Ipea retornou {len(results)} recortes com hashes válidos. Um foi salvo no projeto de ensaio.")

    def backup(self, public):
        budget = self.request("/state")["budget"]
        count = int(self.stack.model)
        require(
            budget["calls"] == count and budget["spent"] == budget["reserved"] == 0
            and all(x["state"] == "measured" and x["input_tokens"] and x["output_tokens"] for x in budget["recent"]),
            "O livro de consumo divergiu da execução local esperada.",
        )
        raw = self.stack.container("backup")
        snapshot = receive(BytesIO(raw), self.stack.folder)
        counts = verify(snapshot)
        require(
            counts["projects"] == 2 and counts["operations"] == 2 + int(public)
            and counts["documents"] == 3 + int(public) and counts["calls"] == count,
            "A cópia restaurada divergiu dos dados sintéticos esperados.",
        )
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as db:
            require(
                not db.execute("SELECT 1 FROM calls WHERE cost>0 OR reservation>0").fetchone()
                and not db.execute("SELECT 1 FROM operations WHERE status!='completed'").fetchone()
                and db.execute("SELECT count(*) FROM reports").fetchone()[0] == counts["operations"],
                "A restauração contém cobranças ou trabalho pendente.",
            )
        ok(f"Cópia verificada por restauração, com {counts['operations']} operações e {counts['evidence']} evidências. Custo de API zero.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--com-modelo", action="store_true", help="Verifica a inferência por CPU com pesos previamente instalados.")
    parser.add_argument("--publico", action="store_true", help="Autoriza uma pesquisa pública por energia solar no Ipea.")
    args = parser.parse_args()
    os.umask(0o077)
    require(not TMP.parent.is_symlink() and not TMP.is_symlink(), "Diretório temporário inválido.")
    TMP.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TMP, prefix="compose-ensaio-") as tmp:
        stack = Stack(Path(tmp), args.com_modelo)
        stack.prepare()
        print("Projeto descartável", stack.name, flush=True)
        try:
            ids = stack.start()
            ok("Pilha local saudável com usuário 10001, permissões restritas e volumes exclusivos.")
            with httpx.Client(base_url=BASE, headers={"Origin": BASE, "X-Moki": "1"}, trust_env=False, timeout=180) as client:
                test = Session(stack, client)
                state = test.research()
                fresh = stack.start(recreate=True)
                require(all(fresh[key] != old for key, old in ids.items()), "Os serviços não foram recriados.")
                test.resume(*state)
                if args.publico:
                    test.public(state[0])
                test.backup(args.publico)
        finally:
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            stack.clean()
            ok("Contêineres, rede e volumes próprios removidos. Porta 8766 livre.")


if __name__ == "__main__":
    def interrupt(*args):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        main()
    except Failure as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        raise SystemExit("Ensaio interrompido.") from None
    except Exception:
        raise SystemExit("O ensaio não pôde confirmar o contrato da instalação local.") from None
