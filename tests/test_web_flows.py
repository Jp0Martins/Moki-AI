"""Fluxos web no SQLite descartável. TestClient, fila e transações reais, rede simulada."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from server import models, open_sources, operations, public_http, references
from server.access import ADDRESS, PREFIX, ticket
from server.api import create_app
from server.db import transaction
from server.discovery import feeds, planner, service
from server.open_sources import Hit
from server.public_http import PublicError

ORIGIN = "http://" + ADDRESS
PLAN = PREFIX + "/web/plan"
START = PREFIX + "/web/start"
STATE = PREFIX + "/state"
PROJECTS = PREFIX + "/projects"
STOP = PREFIX + "/emergency"
QUESTION = "Quais recortes explicam o IPCA no painel de ensaio?"
IBGE = Hit(
    "IPCA no boletim de ensaio",
    "https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/"
    "2013-agencia-de-noticias/releases/123-exemplo",
    "O IPCA da amostra fictícia foi apresentado em um boletim de teste sobre preços.",
    "2024-06-10",
    "comunicado",
)
BCB = Hit(
    "Recorte de serviços do IPCA",
    "https://dadosabertos.bcb.gov.br/dataset/serie-ficticia",
    "O catálogo sintético do IPCA apresenta uma série mensal de preços de serviços.",
    kind="descrição de dados",
)


class Clock:
    """Só os módulos do worker e da prévia usam o relógio de ensaio."""

    now = 1_800_000_000.0

    def time(self):
        return self.now

    monotonic = time

    def sleep(self, seconds):
        assert seconds > 0
        self.now += max(seconds, 0.001)


@contextmanager
def session(db):
    frontend = db.parent / "frontend"
    frontend.mkdir(exist_ok=True)
    app = create_app(db, frontend=frontend)
    with TestClient(
        app, base_url=ORIGIN, headers={"Origin": ORIGIN, "X-Moki": "1"}
    ) as client:
        assert client.post(PREFIX + "/session", json={"token": ticket(db)}).status_code == 200
        yield client


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def approval(preview):
    return {k: v for k, v in preview.items() if k != "warnings"} | {"approved": True}


@dataclass
class Site:
    db: Path
    api: TestClient
    clock: Clock
    sent: list = field(default_factory=list)
    replies: dict = field(default_factory=lambda: {"ibge": [IBGE], "bcb": [BCB]})

    def search(self, key, terms, *, cancelled):
        assert not cancelled()
        # A reserva deve estar visível em uma conexão separada antes de cada envio.
        with transaction(self.db) as db:
            row = db.execute("SELECT provider FROM web_access ORDER BY rowid DESC").fetchone()
            assert row and row["provider"] == key
        self.sent.append((key, terms))
        reply = self.replies[key]
        if isinstance(reply, Exception):
            raise reply
        return reply(cancelled) if callable(reply) else reply

    def preview(self, **fields):
        body = {"question": QUESTION, "providers": ["ibge"], **fields}
        return ok(self.api.post(PLAN, json=body))

    def start(self, **fields):
        preview = self.preview(**fields)
        return ok(self.api.post(START, json=approval(preview)))

    def drain(self):
        for _ in range(15):
            if not operations.tick(self.db, delay=0):
                return
        pytest.fail("A fila de teste não terminou.")

    def operation(self, job):
        workspace = ok(self.api.get(project(job)))
        return next(op for op in workspace["operations"] if op["id"] == job["operation_id"])


def project(job):
    return PROJECTS + "/" + job["project_id"]


def web(job):
    return project(job) + "/web/" + job["operation_id"]


def control(job):
    return project(job) + "/operations/" + job["operation_id"]


@pytest.fixture
def site(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("O ensaio offline tentou iniciar transporte ou modelo real.")

    for target, names in [
        (public_http, ("_resolve", "fetch_api", "fetch_article")),
        (open_sources, ("fetch_api",)),
        (references, ("search", "fetch_api")),
        (feeds, ("article", "fetch", "fetch_api", "fetch_article")),
        (models, ("reply", "synthesize", "web_answer")),
    ]:
        for name in names:
            monkeypatch.setattr(target, name, forbidden)
    monkeypatch.setattr(models, "available_local", lambda: False)
    monkeypatch.setattr(models, "available", lambda _: {"local": False, "openai": False})
    # Isolar a configuração de rede nesta instância simulada, sem alterar o ambiente.
    monkeypatch.setattr(service, "os", SimpleNamespace(environ={}))
    clock = Clock()
    for module in (operations, planner, service):
        monkeypatch.setattr(module, "time", clock)
    with TemporaryDirectory(dir=tmp_path) as sandbox:
        db = Path(sandbox) / "web.sqlite3"
        with session(db) as api:
            instance = Site(db, api, clock)
            monkeypatch.setattr(open_sources, "search", instance.search)
            yield instance
            with transaction(db) as conn:
                assert conn.execute("SELECT count(*) FROM calls").fetchone()[0] == 0
                assert not conn.execute("PRAGMA foreign_key_check").fetchall()


def test_web_contract_from_approval_to_review_save_and_export(site):
    api = site.api
    state = ok(api.get(STATE))
    sources = {row["id"]: row for row in state["web"]["providers"]}
    assert state["web"]["reader"] and "article" not in sources
    assert set(sources["ibge"]) == {"id", "name", "purpose", "language", "enabled"}
    assert all(sources[key]["enabled"] for key in ("ibge", "bcb"))
    plan = site.preview(providers=["ibge", "bcb"])
    assert set(plan) == {
        "question", "terms", "project_id", "conversation_id", "providers", "urls",
        "synthesize", "warnings", "fingerprint",
    }
    assert plan["project_id"] is None and plan["conversation_id"] is None
    assert plan["terms"] == "IPCA" and not plan["synthesize"] and not plan["urls"]
    assert ok(api.get(STATE))["projects"] == [] and not site.sent
    job = ok(api.post(START, json=approval(plan)))
    assert set(job) == {"project_id", "conversation_id", "operation_id"}
    oid = job["operation_id"]
    initial = ok(api.get(project(job)))
    assert initial["conversations"][0]["messages"] == [] and not initial["reports"]
    assert initial["operations"][0]["status"] == "queued" and not site.sent
    assert ok(api.get(STATE))["queue"][0]["id"] == oid
    site.drain()
    assert site.sent == [("ibge", "IPCA"), ("bcb", "IPCA")]
    completed = ok(api.get(project(job)))
    op, = completed["operations"]
    assert op["status"] == "completed" and op["kind"] == "web" and op["goal"] == QUESTION
    assert [s["action"] for s in op["steps"]] == [
        "scope", "public_search", "public_search", "public_assess", "report"
    ]
    assert all(s["status"] == "completed" for s in op["steps"])
    case = op["web"]
    assert set(case) == {
        "terms", "providers", "urls", "synthesize", "conversation_id", "answer",
        "generated", "results", "notes", "coverage", "history",
    }
    assert case["history"] == []
    assert not case["generated"] and case["conversation_id"] == job["conversation_id"]
    assert case["coverage"] == {"domains": 2, "distinct": 2, "dated": 1, "flagged": 1}
    first, second = case["results"]
    assert set(first) == {
        "id", "number", "provider", "title", "url", "host", "kind", "published",
        "created_at", "excerpt", "sha256", "flags", "duplicate_of", "cited",
        "document_id", "evidence_id", "verdict", "note",
    }
    assert first["number"] == 1 and second["number"] == 2
    assert first["cited"] and "[1]" in case["answer"] and second["cited"]
    assert first["sha256"] == sha256(first["excerpt"].encode()).hexdigest()
    assert first["verdict"] == "pending" and first["document_id"] is None
    user, answer = completed["conversations"][0]["messages"]
    assert user["operation_id"] == answer["operation_id"] == oid
    assert (user["role"], user["content"]) == ("user", QUESTION)
    assert (answer["role"], answer["content"]) == ("assistant", case["answer"])
    report, = completed["reports"]
    assert report["operation_id"] == oid and first["sha256"] in report["content"]
    source = web(job) + "/sources/" + first["id"]
    note = {"verdict": "supports", "note": "Parecer sintético ainda sem anexo."}
    assert ok(api.patch(source, json=note)) == note
    assert not ok(api.get(project(job)))["documents"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids, same = pool.map(lambda _: ok(api.post(source + "/save", json={})), range(2))
    assert ids == same and set(ids) == {"document_id", "evidence_id"}
    refreshed = ok(api.get(project(job)))
    document, = refreshed["documents"]
    assert document["id"] == ids["document_id"] and document["name"].endswith(".txt")
    raw = api.get(project(job) + "/documents/" + document["id"] + "/download").content
    assert sha256(raw).hexdigest() == document["sha256"]
    assert all(v in raw.decode() for v in (first["url"], first["sha256"], first["excerpt"]))
    evidence, = [e for e in refreshed["evidence"] if e["id"] == ids["evidence_id"]]
    assert evidence["document_id"] == document["id"] and evidence["operation_id"] == oid
    assert evidence["classification"] == "claim" and evidence["confidence"] == "low"
    assert evidence["source"] == first["url"] and evidence["detail"] == first["excerpt"]
    response = api.get(web(job) + "/export")
    exported = ok(response)
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["cache-control"] == "no-store"
    assert exported["version"] == 2 and exported["operation_id"] == oid
    assert exported["report"] == report["content"] and note["note"] not in exported["report"]
    assert exported["web"]["results"][0] == {**first, **ids, **note}
    assert exported["web"] == refreshed["operations"][0]["web"]
    activity = refreshed["activity"]
    events = [event["event"] for event in activity]
    assert events.count("Leitura pública reservada") == 2
    for event in ("Pesquisa pública autorizada", "Pesquisa documentada", "Revisão de fonte", "Recorte salvo"):
        assert events.count(event) == 1
    assert note["note"] not in str(activity) and first["excerpt"] not in str(activity)
    assert plan["fingerprint"] not in response.text and plan["fingerprint"] not in str(activity)
    assert not ok(api.get(STATE))["queue"] and len(site.sent) == 2


def test_session_origin_explicit_authorization_and_atomic_replay(site):
    api = site.api
    preview = site.preview()
    payload = approval(preview)
    with TestClient(api.app, base_url=ORIGIN) as outsider:
        assert outsider.post(PLAN, json={"question": QUESTION}).status_code == 401
        assert outsider.post(START, json=payload).status_code == 401
    assert api.post(START, json=payload, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert api.post(START, json={**payload, "approved": False}).status_code == 403
    for change in ({"approved": 1}, {"warnings": []}, {"fingerprint": "inválida"}):
        assert api.post(START, json={**payload, **change}).status_code == 422
    for change in (
        {"terms": "PIB"}, {"question": "Outra pergunta?"}, {"providers": ["bcb"]},
        {"urls": ["https://example.org/documento"]}, {"synthesize": True},
    ):
        assert api.post(START, json={**payload, **change}).status_code == 409
    assert not ok(api.get(STATE))["projects"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        statuses = list(pool.map(lambda _: api.post(START, json=payload).status_code, range(3)))
    assert sorted(statuses) == [200, 409, 409]
    assert len(ok(api.get(STATE))["projects"]) == 1 and not site.sent
    site.drain()
    assert api.post(START, json=payload).status_code == 409 and len(site.sent) == 1


def test_expiry_and_model_availability_are_rechecked_without_running_models(site, monkeypatch):
    api = site.api
    expired = approval(site.preview())
    site.clock.sleep(planner.TTL + 1)
    assert api.post(START, json=expired).status_code == 409
    assert api.post(PLAN, json={"question": QUESTION, "synthesize": True}).status_code == 409
    monkeypatch.setattr(models, "available_local", lambda: True)
    plan = site.preview()
    assert plan["synthesize"] is True
    monkeypatch.setattr(models, "available_local", lambda: False)
    assert api.post(START, json=approval(plan)).status_code == 409
    assert not ok(api.get(STATE))["projects"] and not site.sent


def test_explicit_opt_out_still_works_when_local_model_is_advertised(site, monkeypatch):
    monkeypatch.setattr(models, "available_local", lambda: True)
    job = site.start(synthesize=False)
    site.drain()
    op = site.operation(job)
    assert op["status"] == "completed" and not op["web"]["generated"]
    assert all(s["action"] != "public_answer" for s in op["steps"])


@pytest.mark.parametrize("changes", [
    {"question": "x"}, {"question": "x" * 501}, {"terms": "x" * 101},
    {"providers": []}, {"providers": ["ibge", "ibge"]}, {"providers": ["article"]},
    {"providers": ["ibge", "bcb", "camara", "ipea", "crossref"]},
    {"providers": ["desconhecida"]}, {"synthesize": "false"}, {"approved": True},
    {"providers": ["sidra"], "question": "Quais propostas abordam energia solar?"},
    {"providers": ["sidra"], "question": "O que mostra o IPCA-15 deste mês?"},
    {"question": "Quem é a pessoa responsável pelo condomínio vizinho?"},
    {"question": "Encontre o perfil no Instagram da nova diretora"},
    {"question": "Como escanear as portas do servidor da empresa?"},
    {"question": "Liste CVE recentes do roteador do escritório"},
    {"urls": ["https://example.org/materia"] * 2},
    {"urls": [f"https://example.org/artigo-{n}" for n in range(3)]},
])
def test_invalid_previews_have_no_side_effects(site, changes):
    response = site.api.post(PLAN, json={"question": QUESTION, **changes})
    assert response.status_code == 422
    assert not ok(site.api.get(STATE))["projects"] and not site.sent


def test_population_preview_forces_local_calculation_even_without_model(site):
    # models.available_local está falso nesta suíte. A população dispensa a IA.
    preview = ok(site.api.post(PLAN, json={
        "question": "Qual é a população de Portugal?", "synthesize": True,
    }))
    assert preview["providers"] == ["worldbank"]
    assert preview["synthesize"] is False
    assert any("cálculos locais" in warning for warning in preview["warnings"])
    assert not site.sent


def test_ipca15_terms_route_to_catalogs_and_not_to_the_fixed_sidra_series(site):
    preview = ok(site.api.post(PLAN, json={"question": "O que mostra o IPCA-15 deste mês?"}))
    assert preview["terms"] == "IPCA-15"
    assert "sidra" not in preview["providers"]
    assert preview["providers"][0] == "ibge"
    assert not site.sent


def test_urls_only_no_term_and_reader_switch(site, monkeypatch):
    api = site.api
    url = "https://example.org/artigo-de-ensaio"
    plan = ok(api.post(PLAN, json={"question": QUESTION, "urls": [url]}))
    assert plan["providers"] == [] and plan["terms"] == "" and plan["warnings"]
    reader = PREFIX + "/tools/web_article"
    assert ok(api.patch(reader, json={"enabled": False})) == {"enabled": False}
    assert not ok(api.get(STATE))["web"]["reader"]
    assert api.post(START, json=approval(plan)).status_code == 403
    ok(api.patch(reader, json={"enabled": True}))
    job = site.start(providers=[], urls=[url])
    assert api.patch(reader, json={"enabled": False}).status_code == 409
    reads = []

    def article(address, cancelled):
        assert not cancelled()
        reads.append(address)
        return [Hit("Artigo de ensaio", address, IBGE.text, kind="artigo")]

    monkeypatch.setattr(feeds, "article", article)
    site.drain()
    assert reads == [url] and not site.sent
    result, = site.operation(job)["web"]["results"]
    assert result["url"] == url and result["provider"] == "article"
    ok(api.patch(reader, json={"enabled": False}))


def test_article_history_uses_whole_text_and_stays_inside_one_project(site, monkeypatch):
    url = "https://example.org/edicao"
    initial = IBGE.text + " Texto adicional da amostra." * 100
    revised = initial + " Revisão além do recorte."
    versions = iter([initial, initial, revised, revised])

    def article(address, cancelled):
        assert address == url and not cancelled()
        return [Hit("Versão de ensaio", address, next(versions), kind="artigo")]

    monkeypatch.setattr(feeds, "article", article)

    def read(pid=None):
        job = site.start(project_id=pid, providers=[], urls=[url])
        site.drain()
        return ok(site.api.get(web(job) + "/export"))

    first = read()
    pid = first["project_id"]
    second = read(pid)
    unrelated = read()
    final = read(pid)
    assert first["web"]["history"] == unrelated["web"]["history"] == []
    previous = second["web"]["history"][0]
    assert previous["operation_id"] == first["operation_id"] and previous["status"] == "same"
    change, = final["web"]["history"]
    assert change["operation_id"] == second["operation_id"] and change["status"] == "changed"
    assert change["number"] == change["previous_number"] == 1
    start, end = (entry["web"]["results"][0] for entry in (first, final))
    assert start["sha256"] == end["sha256"]
    assert start["content_sha256"] != end["content_sha256"]
    assert "mudou" in final["report"] and not site.sent


def test_project_and_conversation_boundaries_across_operations(site):
    api = site.api
    owner = ok(api.post(PROJECTS, json={
        "name": "Projeto de teste", "goal": "Contexto privado", "instructions": "Somente local"
    }))["id"]
    route = PROJECTS + "/" + owner
    cid = ok(api.post(route + "/conversations", json={"title": "Conversa de ensaio"}))["id"]
    original = site.start(project_id=owner, conversation_id=cid)
    another = site.start(project_id=owner, providers=["bcb"])
    other = site.start(providers=["ibge"])
    assert original["conversation_id"] == cid and another["conversation_id"] != cid
    assert other["project_id"] != owner
    for wrong_pid in (None, other["project_id"]):
        response = api.post(PLAN, json={
            "question": QUESTION, "project_id": wrong_pid, "conversation_id": cid,
        })
        assert response.status_code == 404
    switched = {**original, "project_id": other["project_id"]}
    assert api.post(control(switched) + "/cancel", json={}).status_code == 404
    assert api.patch(route, json={"archived": True}).status_code == 409
    site.drain()
    assert sorted(site.sent) == [("bcb", "IPCA"), ("ibge", "IPCA"), ("ibge", "IPCA")]
    for conversation in ok(api.get(route))["conversations"]:
        expected = original if conversation["id"] == cid else another
        assert len(conversation["messages"]) == 2
        assert all(m["operation_id"] == expected["operation_id"] for m in conversation["messages"])
    result, = site.operation(original)["web"]["results"]
    suffix = "/sources/" + result["id"]
    note = {"verdict": "disputes", "note": "Revisar a amostra."}
    assert api.get(web(switched) + "/export").status_code == 404
    for wrong in (switched, other, another):
        endpoint = web(wrong) + suffix
        assert api.post(endpoint + "/save", json={}).status_code == 404
        assert api.patch(endpoint, json=note).status_code == 404
    assert "Somente local" not in api.get(web(other) + "/export").text
    correct = web(original) + suffix
    for invalid in ({"verdict": "fact"}, {**note, "note": "a" * 601}, {**note, "cited": True}):
        assert api.patch(correct, json=invalid).status_code == 422
    assert api.post(correct + "/save", json={"project_id": owner}).status_code == 422
    assert site.operation(original)["web"]["results"][0]["verdict"] == "pending"
    assert not ok(api.get(project(other)))["documents"]
    saved = ok(api.post(correct + "/save", json={}))
    assert api.get(project(other) + "/documents/" + saved["document_id"]).status_code == 404
    pending = approval(site.preview(project_id=owner))
    ok(api.patch(route, json={"archived": True}))
    assert api.post(START, json=pending).status_code == 409
    assert api.post(correct + "/save", json={}).status_code == 409
    assert api.patch(correct, json=note).status_code == 409
    assert ok(api.get(web(original) + "/export"))["status"] == "completed"


def test_pause_between_sources_keeps_previous_checkpoint_and_locks_switches(site):
    api = site.api
    switch = PREFIX + "/tools/web_ibge"
    pending = approval(site.preview())
    ok(api.patch(switch, json={"enabled": False}))
    assert api.post(START, json=pending).status_code == 403
    assert "ibge" not in ok(api.post(PLAN, json={"question": QUESTION}))["providers"]
    assert api.patch(PREFIX + "/tools/web_invalid", json={"enabled": True}).status_code == 403
    ok(api.patch(switch, json={"enabled": True}))
    job = site.start(providers=["ibge", "bcb"])
    assert operations.tick(site.db, 0) and operations.tick(site.db, 0)
    ok(api.post(control(job) + "/pause", json={}))
    paused = site.operation(job)
    assert paused["status"] == "paused" and len(paused["web"]["results"]) == 1
    assert not operations.tick(site.db, 0) and site.sent == [("ibge", "IPCA")]
    assert ok(api.get(STATE))["resources"]["paused"] == 1
    for provider in ("ibge", "bcb"):
        assert api.patch(PREFIX + "/tools/web_" + provider, json={"enabled": False}).status_code == 409
    ok(api.post(control(job) + "/resume", json={}))
    site.drain()
    finished = site.operation(job)
    assert finished["status"] == "completed"
    assert paused["web"]["results"][0]["id"] == finished["web"]["results"][0]["id"]
    assert site.sent == [("ibge", "IPCA"), ("bcb", "IPCA")]
    ok(api.patch(switch, json={"enabled": False}))


@pytest.mark.parametrize("action", ["pause", "cancel", "emergency"])
def test_stop_during_reserved_get_discards_late_response_and_never_resends(site, action):
    api = site.api
    old_preview = approval(site.preview())
    job = site.start(providers=["ibge", "bcb"])
    route = control(job)

    def stop_inside_read(cancelled):
        if action == "emergency":
            ok(api.post(STOP, json={"enabled": True}))
        else:
            ok(api.post(route + "/" + action, json={}))
        assert cancelled()
        return [IBGE]  # imita uma fonte que respondeu mesmo após o sinal

    site.replies["ibge"] = stop_inside_read
    site.drain()
    current = site.operation(job)
    assert current["status"] == ("cancelled" if action == "cancel" else "paused")
    assert not current["web"]["results"] and site.sent == [("ibge", "IPCA")]
    workspace = ok(api.get(project(job)))
    assert not workspace["reports"] and not workspace["conversations"][0]["messages"]
    if action == "cancel":
        assert api.post(route + "/resume", json={}).status_code == 409
        assert not operations.tick(site.db, 0)
        assert any(a["event"] == "Operação cancelada" for a in workspace["activity"])
        return
    if action == "emergency":
        assert ok(api.get(STATE))["emergency"] is True
        assert api.post(PLAN, json={"question": QUESTION}).status_code == 423
        assert api.post(START, json=old_preview).status_code == 423
        assert api.post(route + "/resume", json={}).status_code == 423
        ok(api.post(STOP, json={"enabled": False}))
        assert api.post(START, json=old_preview).status_code == 409
        assert not operations.tick(site.db, 0)
        controls = ok(api.get(STATE))["controls"]
        assert [a["detail"] for a in controls if a["event"] == "Parada de emergência"] == [
            "Liberada", "Ativada"
        ]
    ok(api.post(route + "/resume", json={}))
    site.drain()
    op = site.operation(job)
    assert op["status"] == "completed" and op["steps"][1]["status"] == "failed"
    result, = op["web"]["results"]
    assert result["provider"] == "bcb" and result["number"] == 1
    assert site.sent == [("ibge", "IPCA"), ("bcb", "IPCA")]
    assert any("reenvio" in note for note in op["web"]["notes"])


@pytest.mark.parametrize("interruption", ["before_reservation", "after_reservation", "after_get"])
def test_expired_worker_reopens_database_and_resumes_at_most_once(site, monkeypatch, interruption):
    plan = site.preview()
    job = ok(site.api.post(START, json=approval(plan)))
    assert operations.tick(site.db, 0)
    abandoned = operations.claim(site.db)
    assert abandoned["index"] == 1 and not operations.claim(site.db)
    if interruption == "after_reservation":
        reserve = service._before_send

        class SimulatedExit(Exception):
            pass

        def interrupted(*args):
            reserve(*args)
            raise SimulatedExit

        with monkeypatch.context() as scoped:
            scoped.setattr(service, "_before_send", interrupted)
            with pytest.raises(SimulatedExit):
                operations.perform(site.db, abandoned)
    elif interruption == "after_get":
        # Perde o resultado em memória, sem confirmar a etapa no banco.
        assert operations.perform(site.db, abandoned)["records"]
    assert not site.operation(job)["web"]["results"]
    site.clock.sleep(300)
    with session(site.db) as reopened:
        site.drain()
        export = ok(reopened.get(web(job) + "/export"))
        assert export["status"] == "completed" and export["steps"][1]["attempt"] == 2
        workspace = ok(reopened.get(project(job)))
        assert len(workspace["reports"]) == 1 and len(workspace["conversations"][0]["messages"]) == 2
        events = [a["event"] for a in workspace["activity"]]
        assert events.count("Etapa recuperada") == events.count("Leitura pública reservada") == 1
        assert reopened.post(START, json=approval(plan)).status_code == 409
        if interruption == "before_reservation":
            assert export["steps"][1]["status"] == "completed"
            assert len(export["web"]["results"]) == 1
        else:
            assert export["steps"][1]["status"] == "failed" and not export["web"]["results"]
            assert any("reenvio" in s for s in export["web"]["notes"])
            assert not workspace["evidence"]
    with transaction(site.db) as db:
        assert not operations.active(db, abandoned)
        assert db.execute("SELECT count(*) FROM web_access").fetchone()[0] == 1
    expected = [] if interruption == "after_reservation" else [("ibge", "IPCA")]
    assert site.sent == expected
    new_job = site.start(project_id=job["project_id"])
    site.drain()
    assert site.sent == [*expected, ("ibge", "IPCA")]
    assert site.operation(new_job)["status"] == "completed"


def test_partial_error_empty_source_and_valid_record_finish_in_one_report(site):
    site.replies["ibge"] = PublicError("Indisponibilidade sintética.")
    site.replies["camara"] = []
    job = site.start(providers=["ibge", "camara", "bcb"])
    site.drain()
    export = ok(site.api.get(web(job) + "/export"))
    assert export["status"] == "completed"
    assert export["steps"][1]["status"] == "failed"
    assert export["steps"][2]["status"] == "completed"
    result, = export["web"]["results"]
    assert result["provider"] == "bcb" and result["number"] == 1 and result["cited"]
    assert "Indisponibilidade sintética" in export["report"]
    assert "Nenhum recorte pertinente" in export["report"]
    assert [k for k, _ in site.sent] == ["ibge", "camara", "bcb"]


def test_no_public_access_mode_cannot_send_or_claim_a_result(site):
    service.os.environ["MOKI_BLOCK_PUBLIC"] = "1"
    job = site.start()
    site.drain()
    case = site.operation(job)["web"]
    assert not site.sent and not case["generated"] and not case["results"]
    assert any("sem rede" in n for n in case["notes"])
    assert not ok(site.api.get(project(job)))["evidence"]
    with transaction(site.db) as db:
        assert db.execute("SELECT count(*) FROM web_access").fetchone()[0] == 0


def test_global_rolling_window_counts_empty_and_failed_attempts_across_projects(site):
    keys = ["ibge", "bcb", "camara", "crossref"]
    site.replies = {k: [] for k in keys}
    site.replies["camara"] = PublicError("Falha de ensaio.")
    assert service.MAX_PER_HOUR == 60
    for _ in range(15):
        job = site.start(providers=keys)
        site.drain()
        assert site.operation(job)["status"] == "completed"
    assert len(site.sent) == 60
    blocked = site.start()
    site.drain()
    assert len(site.sent) == 60
    assert any("60 consultas" in n for n in site.operation(blocked)["web"]["notes"])
    with transaction(site.db) as db:
        starts = [r[0] for r in db.execute(
            "SELECT started FROM web_access WHERE bucket='ibge' ORDER BY started"
        )]
        assert len(starts) == 15 and all(b - a >= 5 for a, b in zip(starts, starts[1:]))
        assert db.execute("SELECT count(DISTINCT project_id) FROM web_access").fetchone()[0] == 15
    site.clock.sleep(3601)
    allowed = site.start()
    site.drain()
    assert len(site.sent) == 61 and site.operation(allowed)["steps"][1]["status"] == "completed"


def test_corrupted_excerpt_cannot_be_exported_saved_or_reviewed(site):
    job = site.start()
    site.drain()
    record, = site.operation(job)["web"]["results"]
    path = web(job) + "/sources/" + record["id"]
    with transaction(site.db, True) as db:
        db.execute("UPDATE web_results SET excerpt='Trecho alterado' WHERE id=?", (record["id"],))
    assert site.api.get(web(job) + "/export").status_code == 409
    assert site.api.patch(path, json={"verdict": "supports"}).status_code == 409
    assert site.api.post(path + "/save", json={}).status_code == 409
    assert not ok(site.api.get(project(job)))["documents"] and len(site.sent) == 1


def test_two_workers_disputing_last_network_slot_reserve_exactly_one(site, monkeypatch):
    monkeypatch.setattr(service, "MAX_PER_HOUR", 1)
    jobs = [site.start(providers=[key]) for key in ("ibge", "bcb")]
    for _ in jobs:
        assert operations.tick(site.db, 0)
    # Fazer as duas etapas aguardarem no mesmo ponto, antes da transação de reserva.
    barrier = Barrier(2, timeout=5)
    reserve = service._before_send

    def simultaneously(*args):
        barrier.wait()
        return reserve(*args)

    with monkeypatch.context() as scoped:
        scoped.setattr(service, "_before_send", simultaneously)
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert all(pool.map(lambda _: operations.tick(site.db, 0), jobs))
    site.drain()
    completed = [site.operation(job) for job in jobs]
    assert all(op["status"] == "completed" for op in completed)
    assert sorted(op["steps"][1]["status"] for op in completed) == ["completed", "failed"]
    assert len(site.sent) == 1
    with transaction(site.db) as db:
        assert db.execute("SELECT count(*) FROM web_access").fetchone()[0] == 1


def test_queue_over_capacity_rolls_back_and_does_not_consume_authorization(site):
    jobs = [site.start() for _ in range(16)]
    request = approval(site.preview())
    assert site.api.post(START, json=request).status_code == 429
    state = ok(site.api.get(STATE))
    assert len(state["projects"]) == len(state["queue"]) == 16
    ok(site.api.post(control(jobs[0]) + "/cancel", json={}))
    ok(site.api.post(START, json=request))
    assert len(ok(site.api.get(STATE))["projects"]) == 17 and not site.sent


@pytest.mark.parametrize("change", [
    "UPDATE operations SET authorized=0",
    "UPDATE operations SET goal='Outra pergunta sobre o IPCA'",
    """UPDATE web_cases SET providers='["bcb"]'""",
    "UPDATE web_cases SET terms='PIB'",
    "UPDATE web_cases SET synthesize=1",
])
def test_interrupted_plan_with_inconsistent_saved_scope_cannot_send(site, change):
    job = site.start()
    assert operations.tick(site.db, 0)
    ok(site.api.post(control(job) + "/pause", json={}))
    with transaction(site.db, True) as db:
        db.execute(change)
    ok(site.api.post(control(job) + "/resume", json={}))
    site.drain()
    assert not site.sent
    assert site.operation(job)["status"] == "failed"
    with transaction(site.db) as db:
        assert db.execute("SELECT count(*) FROM web_access").fetchone()[0] == 0


def test_reader_refuses_another_valid_article_after_resume(site, monkeypatch):
    job = site.start(providers=[], urls=["https://example.org/aprovado"])
    assert operations.tick(site.db, 0)
    ok(site.api.post(control(job) + "/pause", json={}))
    with transaction(site.db, True) as db:
        db.execute("UPDATE web_cases SET urls=?", ('["https://example.org/outro-artigo"]',))
    reads = []
    monkeypatch.setattr(feeds, "article", lambda url, cancelled: reads.append(url) or [])
    ok(site.api.post(control(job) + "/resume", json={}))
    site.drain()
    assert not reads and site.operation(job)["status"] == "failed"
    with transaction(site.db) as db:
        assert db.execute("SELECT count(*) FROM web_access").fetchone()[0] == 0


def test_result_cannot_be_rerouted_into_another_conversation_after_get(site):
    job = site.start()
    assert operations.tick(site.db, 0) and operations.tick(site.db, 0)
    another = ok(site.api.post(project(job) + "/conversations", json={"title": "Outra"}))
    with transaction(site.db, True) as db:
        db.execute("UPDATE web_cases SET conversation_id=?", (another["id"],))
    site.drain()
    state = ok(site.api.get(project(job)))
    assert state["operations"][0]["status"] == "failed"
    assert not state["reports"] and not any(c["messages"] for c in state["conversations"])
    assert site.sent == [("ibge", "IPCA")]

