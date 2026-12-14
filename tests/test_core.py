import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from server import knowledge, models
from server import operations as ops
from server.access import ADDRESS, ticket
from server.access import PREFIX as A
from server.api import create_app
from server.db import ROOT, Problem, transaction

HOST = "http://" + ADDRESS
AUTH = {"Origin": HOST, "X-Moki": "1"}
P = A + "/projects"


@pytest.fixture
def db(tmp_path):
    return tmp_path / "test.sqlite"


@pytest.fixture
def client(db):
    with TestClient(create_app(db), base_url=HOST, headers=AUTH) as api:
        assert api.post(A + "/session", json={"token": ticket(db)}).status_code == 200
        yield api


def project(client, name="Projeto Teste"):
    r = client.post(P, json={"name": name, "goal": "Separar fontes"})
    assert r.status_code == 200
    return P + "/" + r.json()["id"]


def demo(client):
    r = client.post(A + "/demo", json={})
    assert r.status_code == 200, r.text
    return P + "/" + r.json()["id"]


def execute(db):
    for _ in range(30):
        if not ops.tick(db, 0):
            break
    else:
        pytest.fail("Fila sem fim")


def test_auth(db):
    with TestClient(create_app(db), base_url=HOST) as client:
        assert client.get(A + "/state").status_code == 401
        login = A + "/session"
        data = {"token": ticket(db)}
        assert client.post(login, json=data).status_code == 403
        assert (
            client.post(
                login, json=data, headers={**AUTH, "Origin": "https://outro.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.post(login, json=data, headers={**AUTH, "Host": "outro.invalid"}).status_code
            == 403
        )
        ok = client.post(login, json=data, headers=AUTH)
        assert ok.status_code == 200
        cookie = ok.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert client.post(login, json=data, headers=AUTH).status_code == 401
        state = client.get(A + "/state")
        assert state.status_code == 200
        assert state.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in state.headers["content-security-policy"]
        assert (
            client.get(A + "/state", headers={"Sec-Fetch-Site": "cross-site"}).status_code
            == 403
        )
        assert client.post(A + "/logout", headers=AUTH).status_code == 200
        assert client.get(A + "/state").status_code == 401
        data = {"token": ticket(db)}
        os.utime(db.parent / "login", (1, 1))
        assert client.post(login, json=data, headers=AUTH).status_code == 401


def test_validation(client):
    assert client.post(P, json={"name": "  ", "goal": "x"}).status_code == 422
    assert client.post(P, json={"name": "x", "goal": "x", "archived": True}).status_code == 422
    assert client.post(P, json={"name": "x", "goal": "x" * 50000}).status_code == 413
    secret = "sk-" + "example" * 8
    r = client.post(P, json={"name": "x", "goal": secret})
    assert r.status_code == 422 and secret not in r.text
    assert (
        client.post(P, content="plain", headers={"Content-Type": "text/plain"}).status_code
        == 415
    )
    p = project(client)
    for name, b, status in [
        ("bad.exe", b"ABC", 422),
        ("a.txt", b"x" * (4 * 1024 * 1024 + 1), 413),
        ("../case.txt", b"Z", 422),
        ("file.txt", secret.encode(), 422),
        ("file.txt", b"", 422),
    ]:
        r = client.post(p + "/documents", files={"file": (name, b)})
        assert r.status_code == status and secret not in r.text, (name, r.text)
    assert client.get(p).json()["documents"] == []


def test_isolation(client, db):
    a, b = project(client, "A"), project(client, "B")
    data = "Somente Beta · ID SENHADOCASO-ABCD".encode()
    r = client.post(
        b + "/documents",
        files={"file": ("fonte.txt", data)},
        data={"source": "Autor B"},
    )
    did = r.json()["id"]
    assert (
        client.post(b + "/documents", files={"file": ("renomeado.txt", data)}).status_code
        == 409
    )
    assert client.get(b + "/documents/" + did + "/download").content == data
    assert (
        client.get(b + "/documents/" + did).json()["sha256"] == hashlib.sha256(data).hexdigest()
    )
    assert client.get(a + "/documents/" + did).status_code == 404
    assert client.get(a + "/documents/" + did + "/download").status_code == 404
    assert (
        client.post(
            a + "/operations",
            json={
                "goal": "buscar",
                "kind": "research",
                "criteria": "provar",
                "document_ids": [did],
            },
        ).status_code
        == 404
    )
    info = {
        "title": "t",
        "detail": "d",
        "classification": "claim",
        "source": "s",
        "confidence": "low",
        "severity": "info",
        "document_id": did,
    }
    assert client.post(a + "/evidence", json=info).status_code == 404
    assert client.post(b + "/evidence", json=info).status_code == 200
    cid = client.post(a + "/conversations", json={"title": "Olá"}).json()["id"]
    assert (
        client.post(
            b + "/conversations/" + cid + "/messages",
            json={"content": "x", "model": "local"},
        ).status_code
        == 404
    )
    mid = client.post(b + "/memory", json={"content": "NUNCA_MISTURAR"}).json()["id"]
    assert client.delete(a + "/memory/" + mid).status_code == 404
    with transaction(db) as conn:
        _, prompt = knowledge.context(conn, a.split("/")[-1], cid, "Beta")
        assert "SENHADOCASO" not in prompt and "NUNCA_MISTURAR" not in prompt
    assert client.delete(b + "/memory/" + mid).status_code == 200
    assert client.patch(a, json={"archived": True}).json()["archived"]
    assert client.post(a + "/memory", json={"content": "x"}).status_code == 409
    assert client.patch(a, json={"archived": False}).status_code == 200
    assert client.patch(a, json={"name": "Renomeado"}).json()["name"] == "Renomeado"


def test_demo_and_security(db, client):
    p = demo(client)
    execute(db)
    w = client.get(p).json()
    o = w["operations"][0]
    assert o["status"] == "completed" and all(s["status"] == "completed" for s in o["steps"])
    assert w["reports"] and w["relations"] and w["evidence"]
    assert "Instituto Aurora" in str(w["relations"])
    assert all(
        e["document_id"] in o["document_ids"] and len(e["sha256"]) == 64 for e in w["evidence"]
    )
    assert client.post(p + "/reports", json={"title": "Consolidado"}).status_code == 200
    assert (
        client.post(
            p + "/relations",
            json={"subject": "Lume", "predicate": "financia", "object": "Horizonte"},
        ).status_code
        == 200
    )
    did = next(i["id"] for i in w["documents"] if i["name"] == "headers.json")
    body = dict(
        kind="security",
        document_ids=[did],
        goal="Revisar perfil",
        criteria="Registrar controles",
    )
    assert client.post(p + "/operations", json=body).status_code == 403
    body["authorized"] = True
    assert (
        client.post(
            p + "/operations", json={**body, "document_ids": o["document_ids"]}
        ).status_code
        == 422
    )
    assert client.patch(A + "/tools/zap", json={"enabled": True}).status_code == 403
    assert client.patch(A + "/tools/headers", json={"enabled": False}).status_code == 200
    assert client.post(p + "/operations", json=body).status_code == 403
    assert client.patch(A + "/tools/headers", json={"enabled": True}).status_code == 200
    sec = client.post(p + "/operations", json=body).json()
    assert client.patch(A + "/tools/headers", json={"enabled": False}).status_code == 409
    execute(db)
    result = client.get(p).json()
    assert result["operations"][0]["status"] == "completed"
    assert result["reports"][0]["operation_id"] == sec["id"]
    assert any(e["tool"] == "headers" and e["document_id"] == did for e in result["evidence"])
    assert client.get(A + "/state").json()["budget"]["calls"] == 0


def test_signals_and_stale_worker(db, client):
    p = demo(client)
    oid = client.get(p).json()["operations"][0]["id"]
    route = p + "/operations/" + oid
    assert client.patch(p, json={"archived": True}).status_code == 409
    stale = ops.claim(db)
    assert client.post(route + "/pause", json={}).status_code == 200
    with transaction(db) as conn:
        assert not ops.active(conn, stale)
    assert not ops.tick(db, 0)
    assert client.post(route + "/resume", json={}).status_code == 200
    assert ops.tick(db, 0)
    assert client.post(A + "/emergency", json={"enabled": True}).status_code == 200
    assert client.get(p).json()["operations"][0]["status"] == "paused"
    assert client.post(route + "/resume", json={}).status_code == 423
    assert client.post(A + "/emergency", json={"enabled": False}).status_code == 200
    assert client.post(route + "/resume", json={}).status_code == 200
    assert ops.tick(db, 0)
    assert client.post(route + "/cancel", json={}).status_code == 200
    execute(db)
    assert client.post(route + "/resume", json={}).status_code == 409
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "cancelled" and w["reports"] == []
    assert w["evidence"]


def test_worker_crash(db, client):
    p = demo(client)
    assert ops.tick(db, 0)
    code = """from server.operations import claim
from pathlib import Path
import sys,time
op=claim(Path(sys.argv[1]))
print(op['index'],flush=True)
time.sleep(300)"""
    with subprocess.Popen(
        [sys.executable, "-c", code, str(db)], stdout=subprocess.PIPE, cwd=ROOT
    ) as proc:
        try:
            assert proc.stdout.readline().strip() == b"1"
        finally:
            proc.kill()
            proc.wait()
    assert not ops.tick(db, 0)
    with transaction(db, True) as conn:
        conn.execute("UPDATE operations SET expires=0")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(execute, [db] * 3))
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "completed"
    assert any(a["event"] == "Etapa recuperada" for a in w["activity"])
    assert len(w["reports"]) == 1
    assert len(set(e["sha256"] for e in w["evidence"])) == len(w["evidence"])


def test_bad_lab(db, client):
    p = project(client)
    did = client.post(p + "/documents", files={"file": ("headers.json", b'{"x":"y"}')}).json()[
        "id"
    ]
    r = client.post(
        p + "/operations",
        json=dict(
            goal="Teste",
            criteria="Validar",
            kind="security",
            authorized=True,
            document_ids=[did],
        ),
    )
    assert r.status_code == 200
    execute(db)
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "failed" and w["operations"][0]["error"]
    assert not w["reports"]


@pytest.mark.skipif(
    os.environ.get("MOKI_TEST_LOCAL_MODEL") != "1", reason="modelo local opcional"
)
def test_real_local_context(db, client):
    p = project(client)
    client.post(
        p + "/memory", json={"content": "O código de referência deste caso é LUME-735."}
    )
    cid = client.post(p + "/conversations", json={"title": "Perguntas"}).json()["id"]
    r = client.post(
        p + "/conversations/" + cid + "/messages",
        json={
            "content": "Responda apenas com o código de referência armazenado na memória deste caso.",
            "model": "local",
        },
    )
    assert r.status_code == 200, r.text
    assert "LUME-735" in r.json()["content"]
    assert len(client.get(p).json()["conversations"][0]["messages"]) == 2
    b = client.get(A + "/state").json()["budget"]
    assert (
        b["calls"] == 1 and b["spent"] == 0 and b["input_tokens"] > 0 and b["output_tokens"] > 0
    )


@pytest.mark.skipif(os.environ.get("MOKI_TEST_LOCAL_MODEL") != "1", reason="modelo opcional")
def test_local_agent_operation(client, db):
    p = demo(client)
    execute(db)
    ids = client.get(p).json()["operations"][0]["document_ids"]
    r = client.post(
        p + "/operations",
        json={
            "kind": "research",
            "goal": "Qual a divergência nas datas da coleta?",
            "criteria": "Comparar boletim e ata",
            "document_ids": ids,
            "synthesize": True,
            "review": True,
        },
    )
    assert r.status_code == 200
    oid = r.json()["id"]
    execute(db)
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "completed"
    critique, inference = w["evidence"][:2]
    assert (
        critique["title"] == "Revisão crítica com IA local"
        and critique["classification"] == "inference"
    ), critique
    assert len(critique["detail"]) > 50 and critique["operation_id"] == oid
    assert inference["tool"] == models.LOCAL and inference["classification"] == "inference", w[
        "operations"
    ][0]
    assert "18" in inference["detail"] and "21" in inference["detail"], inference["detail"]
    assert "Síntese com IA local" in w["reports"][0]["content"]
    usage = client.get(A + "/state").json()["budget"]["usage"]
    assert usage[0]["operation_id"] == oid and usage[0]["cost"] == 0 and usage[0]["calls"] == 2
    assert client.get(A + "/state").json()["resources"]["processing_ms"] > 0


def test_public_feed(client, monkeypatch):
    from server import source

    calls = []

    def feed():
        calls.append(1)
        return b"<rss><channel><item><title>Teste sintetico</title></item></channel></rss>"

    monkeypatch.setattr(source, "download", feed)
    p = project(client)
    assert client.post(p + "/sources/nasa", json={"url": "outro"}).status_code == 422
    assert not calls
    assert client.post(p + "/sources/nasa", json={}).status_code == 200
    assert client.post(p + "/sources/nasa", json={}).status_code == 429
    docs = client.get(p).json()["documents"]
    assert (
        len(calls) == 1
        and docs[0]["source"] == source.URL
        and "sintetico" in docs[0]["preview"]
    )


@pytest.mark.parametrize(
    "status,ctype,body",
    [
        (302, "text/xml", b""),
        (429, "text/xml", b""),
        (200, "text/html", b"<h1>Erro</h1>"),
        (200, "text/xml", b"A" * 2100000),
    ],
)
def test_fixed_source_limits(monkeypatch, status, ctype, body):
    from contextlib import contextmanager

    import httpx

    from server import source

    @contextmanager
    def fake(self, method, url, headers):
        assert method == "GET" and url == source.URL and "Authorization" not in headers
        yield httpx.Response(
            status, headers={"content-type": ctype}, stream=httpx.ByteStream(body)
        )

    monkeypatch.setattr(httpx.Client, "stream", fake)
    with pytest.raises(Problem):
        source.download()


def test_same_file_name_and_fallback(client, db, monkeypatch):
    p = project(client)
    ids = []
    for content in (
        "Instituto Aurora apoia Projeto Norte.",
        "Instituto Aurora apoia Projeto Sul.",
    ):
        ids.append(
            client.post(
                p + "/documents", files={"file": ("nota.txt", content.encode())}
            ).json()["id"]
        )
    monkeypatch.setattr(models, "available_local", lambda: True)
    seen = []

    def fail(args, request, *_):
        seen.append(request["user"])
        raise Problem(422, "Falha simulada")

    monkeypatch.setattr(models, "execute", fail)
    result = client.post(
        p + "/operations",
        json={
            "document_ids": ids,
            "kind": "research",
            "goal": "Qual o suporte?",
            "criteria": "Revisar projetos",
            "synthesize": True,
        },
    )
    assert result.status_code == 200
    execute(db)
    w = client.get(p).json()
    assert "Projeto Norte" in seen[0] and "Projeto Sul" in seen[0]
    assert "indisponível" in w["reports"][0]["content"]
    assert w["operations"][0]["steps"][-2]["status"] == "failed"
    assert w["operations"][0]["status"] == "completed"
    assert client.patch(p, json={"archived": True}).status_code == 200


def test_manual_redaction(client):
    p = project(client)
    for note in [
        "cookie: synthetic-only",
        "senha: oculta",
        "api_key: somente-teste",
        "sk-" + "a" * 10 + "\u200b" + "x" * 20,
    ]:
        r = client.post(p + "/memory", json={"content": note})
        assert r.status_code == 422 and note not in r.text


def test_private_preview_matches_masked_input_and_first_chat(client, db, monkeypatch):
    p = project(client)
    b = project(client, "B")
    ref = "🟢 Projeto Semente, contato contato@example.invalid."
    doc = client.post(p + "/documents", files={"file": ("original.txt", ref.encode())}).json()[
        "id"
    ]
    other = client.post(b + "/conversations", json={"title": "Outra"}).json()["id"]
    question = "Resuma original.txt"
    assert (
        client.post(
            p + "/preview", json={"content": question, "conversation_id": other}
        ).status_code
        == 404
    )
    preview = client.post(
        p + "/preview", json={"content": question, "conversation_id": None}
    ).json()
    assert "example.invalid" not in str(preview) and "Semente" in preview["input"]
    assert len(preview["fingerprint"]) == 64 and not client.get(p).json()["conversations"]
    assert doc not in str(preview)
    assert client.get(A + "/state").json()["budget"]["calls"] == 0
    cid = client.post(p + "/conversations", json={"title": "Teste"}).json()["id"]
    target = p + "/conversations/" + cid + "/messages"
    body = {"model": "openai", "approved": True, "content": question}
    assert client.post(target, json=body).status_code == 403
    calls = []

    def fake(key, instructions, data):
        calls.append((instructions, data))
        return {"input_tokens": 12, "output_tokens": 3, "text": "Exemplo simulado"}

    monkeypatch.setattr(models, "credential", lambda path: "SINTÉTICA")
    monkeypatch.setattr(models, "_send", fake)
    r = client.post(target, json={**body, "fingerprint": preview["fingerprint"]})
    assert r.status_code == 200, r.text
    assert calls == [(preview["instructions"], preview["input"])]
    refs = [{"document_id": doc, "name": "original.txt", "position": 0, "length": len(ref)}]
    assert r.json()["references"] == refs
    assert client.get(p).json()["conversations"][0]["messages"][-1]["references"] == refs
    assert doc not in str(client.get(b).json())


def test_prioritize_originals_and_versions(client, db):
    p = project(client)
    versions = []
    for i in range(6):
        text = f"Referência nº {i}"
        name = "nota.txt" if i < 2 else f"outra-{i}.txt"
        client.post(p + "/documents", files={"file": (name, text.encode())}).raise_for_status()
        if i < 2:
            versions.append(hashlib.sha256(text.encode()).hexdigest()[:10])
    preview = client.post(p + "/preview", json={"content": "Resuma NOTA.txt"}).json()
    assert all(v in preview["input"] for v in versions)
    assert "outra-" not in preview["input"]
    docs = client.get(p).json()["documents"]
    ids = [doc["id"] for doc in docs if doc["name"] == "nota.txt"]
    client.post(
        p + "/operations",
        json={
            "kind": "research",
            "goal": "conferir",
            "criteria": "dois arquivos",
            "document_ids": ids,
        },
    ).raise_for_status()
    execute(db)
    md = client.get(p).json()["reports"][0]["content"]
    for v in versions:
        assert md.count("nota.txt (" + v + ")") >= 2


def test_emergency_release_and_demo_epoch(client, db, monkeypatch):
    from server import api

    def reset():
        with transaction(db, True) as c:
            ops.emergency(c, True)
            ops.emergency(c, False)
            ops.emergency(c, False)
        return []

    monkeypatch.setattr(api, "demo_sources", reset)
    assert client.post(A + "/demo", json={}).status_code == 409
    with transaction(db) as c:
        assert c.execute("SELECT epoch FROM control").fetchone()[0] == 2
    assert client.get(A + "/state").json()["projects"] == []


def test_compare_provenance_and_scope(db, client):
    p = demo(client)
    execute(db)
    w = client.get(p).json()
    op = w["operations"][0]
    assert [s["action"] for s in op["steps"]] == [
        "scope",
        "research",
        "research",
        "compare",
        "report",
    ]
    assert all(s["elapsed_ms"] >= 0 and s["attempt"] == 1 for s in op["steps"])
    different = [e for e in w["evidence"] if e["tool"] == "compare"]
    assert len(different) == 1
    e = different[0]
    assert "18" in e["detail"] and "21" in e["detail"]
    assert {e["document_id"], *e["related_document_ids"]} == set(op["document_ids"])
    assert "Uma possível divergência" in w["reports"][0]["content"]
    assert "2 de 2" in w["reports"][0]["content"]
    assert client.patch(A + "/tools/compare", json={"enabled": False}).is_success
    data = dict(
        goal="Analisar", criteria="Ler", document_ids=op["document_ids"], kind="research"
    )
    assert client.post(p + "/operations", json={**data, "review": True}).status_code == 422
    new = client.post(p + "/operations", json=data).json()
    assert "compare" not in [s["action"] for s in new["steps"]]
    execute(db)
    assert not any(
        e["tool"] == "compare" and e["operation_id"] == new["id"]
        for e in client.get(p).json()["evidence"]
    )


def test_invalid_provenance_cannot_escape_selection(db, client, monkeypatch):
    p = demo(client)
    docs = client.get(p).json()["documents"]
    real = ops.parse

    def fake(action, *a, **kw):
        if action == "compare":
            return [
                {
                    "document_ids": [
                        kw["records"][0]["id"],
                        next(d["id"] for d in docs if d["name"] == "headers.json"),
                    ],
                    "classification": "inference",
                }
            ]
        return real(action, *a, **kw)

    monkeypatch.setattr(ops, "parse", fake)
    execute(db)
    data = client.get(p).json()
    assert data["operations"][0]["status"] == "failed" and not data["reports"]
    assert not any(e["tool"] == "compare" for e in data["evidence"])


def test_report_blocks_missing_coverage(db, client):
    p = demo(client)
    for _ in range(4):
        assert ops.tick(db, 0)
    with transaction(db, True) as c:
        c.execute("DELETE FROM evidence WHERE tool='research'")
    execute(db)
    data = client.get(p).json()
    assert data["operations"][0]["status"] == "failed" and not data["reports"]
    assert "sem evidências" in data["operations"][0]["error"]


def test_review_does_not_run_without_synthesis(db, client, monkeypatch):
    p = demo(client)
    execute(db)
    ids = client.get(p).json()["operations"][0]["document_ids"]
    monkeypatch.setattr(models, "available_local", lambda: True)
    calls = []

    def failed(*args, **kwargs):
        calls.append(1)
        raise Problem(429, "ocupado")

    monkeypatch.setattr(models, "execute", failed)
    data = dict(
        goal="Comparar as fontes",
        criteria="Datas",
        document_ids=ids,
        kind="research",
        synthesize=True,
        review=True,
    )
    client.post(p + "/operations", json=data).raise_for_status()
    execute(db)
    w = client.get(p).json()
    assert calls == [1] and w["operations"][0]["status"] == "completed"
    assert w["reports"][0]["content"].count("Etapa opcional indisponível") == 2
    assert sum(a["event"] == "Etapa omitida" for a in w["activity"]) == 2


def test_long_term_search_and_forget(client, db):
    from server.db import initialize

    a, b = project(client, "Teste de memória"), project(client, "Projeto distinto")
    for dest, number in ((a, "ALFA-821"), (b, "BETA-502")):
        note = "Uma anotação sintética. " * 30 + "O código das bússolas é " + number + "."
        r = client.post(dest + "/memory", json={"content": note})
        r.raise_for_status()
        if dest == a:
            mid = r.json()["id"]
        for i in range(8):
            client.post(
                dest + "/memory", json={"content": f"Anotação de rotina {i}"}
            ).raise_for_status()
    question = {"content": "Quais são os dados das bussolas?"}
    preview = client.post(a + "/preview", json=question).json()["input"]
    assert "ALFA-821" in preview and "BETA-502" not in preview
    initialize(db)
    initialize(db)
    with transaction(db) as c:
        assert c.execute("SELECT COUNT(*) FROM context_fts").fetchone()[0] == 18
    assert client.delete(a + "/memory/" + mid).is_success
    assert "ALFA-821" not in client.post(a + "/preview", json=question).json()["input"]
    with transaction(db) as c:
        assert (
            c.execute("SELECT COUNT(*) FROM context_fts WHERE record_id=?", (mid,)).fetchone()[
                0
            ]
            == 0
        )


def test_evidence_search_selection_and_migration(client, db):
    from server.db import initialize

    p = project(client)
    doc = client.post(p + "/documents", files={"file": ("principal.txt", b"Anotacoes")}).json()[
        "id"
    ]
    data = dict(
        title="Monitoramento do litoral",
        classification="claim",
        source="Texto do exemplo",
        confidence="low",
        severity="info",
    )
    for i in range(12):
        client.post(
            p + "/evidence",
            json=dict(
                **data, detail="O emissário está junto à foz." if i == 0 else f"Outro dado {i}"
            ),
        ).raise_for_status()
    with transaction(db, True) as c:
        c.execute("DELETE FROM context_fts")
    initialize(db)
    question = {"content": "Onde está o emissario?"}
    assert "junto à foz" in client.post(p + "/preview", json=question).json()["input"]
    focused = client.post(
        p + "/preview", json={"content": "O que diz principal.txt sobre o emissário?"}
    ).json()["input"]
    assert "junto à foz" not in focused and doc not in focused


def test_mixed_sources_through_sandbox_and_two_defensive_profiles(client, db):
    """8 tipos no limite de uma pesquisa, depois dois perfis sem rede."""
    import json
    from test_capabilities import ATOM, CSV, HEADERS, HTML, MANIFEST, NOTE, RSS, _docx, _pdf

    p = project(client, "Ensaio de formatos")
    case = [
        ("evento.txt", NOTE.encode()),
        ("indicadores.csv", CSV.encode()),
        ("registro.json", b'{"sensores":4}'),
        ("folder.html", HTML),
        ("noticias.rss", RSS),
        ("historico.atom", ATOM),
        ("reuniao.docx", _docx()),
        ("aviso.pdf", _pdf()),
    ]

    def upload(name, blob):
        resp = client.post(p + "/documents", files={"file": (name, blob)})
        assert resp.status_code == 200, (name, resp.text)
        did = resp.json()["id"]
        assert client.get(p + "/documents/" + did + "/download").content == blob
        return did

    ids = [upload(name, blob) for name, blob in case]
    body = dict(
        kind="research",
        goal="Pesquisar datas e medições documentadas",
        criteria="Cobrir as oito fontes",
        document_ids=ids,
    )
    first = client.post(p + "/operations", json=body)
    first.raise_for_status()
    execute(db)
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "completed", w["operations"][0]
    assert {x["document_id"] for x in w["evidence"]} == set(ids)
    assert "8 de 8" in w["reports"][0]["content"]
    assert "NAO_INCLUIR" not in str(w["evidence"]) and "OCULTO" not in str(w["evidence"])
    lab = [
        upload("package.json", json.dumps(MANIFEST).encode()),
        upload("headers.json", json.dumps(HEADERS).encode()),
    ]
    assert (
        client.post(p + "/operations", json={**body, "document_ids": ids + lab[:1]}).status_code
        == 422
    )
    audit = {
        **body,
        "kind": "security",
        "goal": "Checar amostras autorizadas",
        "criteria": "Conferir dois perfis",
        "document_ids": lab,
    }
    assert client.post(p + "/operations", json=audit).status_code == 403
    r = client.post(p + "/operations", json={**audit, "authorized": True})
    r.raise_for_status()
    execute(db)
    w = client.get(p).json()
    assert w["operations"][0]["status"] == "completed"
    assert {e["tool"] for e in w["evidence"] if e["operation_id"] == r.json()["id"]} == {
        "headers",
        "dependencies",
    }
    assert "ROTINA_SINTETICA" not in w["reports"][0]["content"]
    assert client.get(A + "/state").json()["budget"]["calls"] == 0


def test_queue_progress_and_global_controls_without_project_content(db, client):
    first = demo(client)
    second = demo(client)
    initial = client.get(A + "/state").json()
    assert not initial["controls"]
    assert {item["project_id"] for item in initial["queue"]} == {
        first.split("/")[-1],
        second.split("/")[-1],
    }
    assert ops.tick(db, 0)
    assert client.post(A + "/emergency", json={"enabled": True}).status_code == 200
    state = client.get(A + "/state").json()
    assert sum(item["completed"] for item in state["queue"]) == 1
    for item in state["queue"]:
        assert set(item) == {"id", "project_id", "kind", "status", "completed", "total"}
        assert item["status"] == "paused" and item["total"] == 5
        path = P + "/" + item["project_id"] + "/operations/" + item["id"]
        assert client.post(path + "/cancel", json={}).status_code == 200
    assert client.get(A + "/state").json()["queue"] == []
    assert client.patch(A + "/tools/headers", json={"enabled": False}).status_code == 200
    assert [r["event"] for r in client.get(A + "/state").json()["controls"]] == [
        "Ferramenta configurada",
        "Parada de emergência",
    ]
