"""Missões de inteligência de ponta a ponta: API, fila real, SQLite descartável e fontes sintéticas."""

import io
import json
import time
import zipfile
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from server import operations
from server.access import ADDRESS, PREFIX, ticket
from server.api import create_app
from server.db import sha, transaction
from server.intel import engine, missions, replay, sources

ORIGIN = "http://" + ADDRESS
INTEL = PREFIX + "/intel"
ORG = dict(
    target="Aurora Redes",
    target_type="organization",
    objective="Perfil, exposição a vulnerabilidades e sinais de imitação da marca.",
    domains=[replay.DOMAIN],
    feeds=[f"https://www.{replay.DOMAIN}/avisos/feed.xml"],
    requirements=["Qual é a resposta do fabricante às falhas exploradas no AuroraOS?"],
    hypotheses=["A falha do AuroraOS foi explorada em campanhas de ransomware",
                "A falha do AuroraOS não teve exploração confirmada"],
    cadence_hours=0,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("MOKI_BLOCK_PUBLIC", "1")
    monkeypatch.setenv("MOKI_INTEL_REPLAY", "sintetico")
    monkeypatch.setattr(engine, "_spacing", lambda provider: 0)
    monkeypatch.setattr(missions.models, "available_local", lambda: False)


@contextmanager
def session(db):
    frontend = db.parent / "frontend"
    frontend.mkdir(exist_ok=True)
    with TestClient(create_app(db, frontend=frontend), base_url=ORIGIN,
                    headers={"Origin": ORIGIN, "X-Moki": "1"}) as client:
        assert client.post(PREFIX + "/session", json={"token": ticket(db)}).status_code == 200
        yield client


@pytest.fixture
def db(tmp_path):
    return tmp_path / "intel.sqlite"


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def approve(client, body):
    if "sources" in body and "feed" not in body["sources"]:
        body = dict(body, feeds=[])
    preview = ok(client.post(INTEL + "/plan", json=body))
    return preview, ok(client.post(INTEL + "/start", json=preview["request"] | {
        "fingerprint": preview["fingerprint"], "approved": True}))


def drain(db, rounds=40):
    for _ in range(rounds):
        created = missions.schedule(db)
        worked = False
        while operations.tick(db, 0):
            worked = True
        if not created and not worked:
            return


def detail(client, started):
    return ok(client.get(f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}"))


def test_organization_mission_runs_end_to_end_with_professional_product(db):
    with session(db) as client:
        preview, started = approve(client, ORG)
        plan = preview["plan"]
        assert plan["sources"][:4] == ["wikidata", "wikipedia", "rdap", "wayback"]
        assert {"kev", "nvd", "epss", "gdelt_doc", "feed"} <= set(plan["sources"])
        assert plan["per_round"] == sum(
            sources.SOURCES[t["provider"]]["requests"] if t["provider"] in sources.SOURCES else 1 for t in plan["tasks"])
        assert any("Pessoas não são alvo" in w for w in preview["warnings"])
        drain(db)
        view = detail(client, started)
        assert view["status"] == "completed" and view["rounds"] == 1
        assert view["stop_reason"] == "1 de 1 rodadas concluídas."
        assert view["requests"] <= view["max_requests"]
        a = view["assessment"]
        keys = {f["key"]: f for f in a["profile"]}
        assert keys["sede"]["contradiction"] and keys["fundação"]["contradiction"]
        assert {v["value"] for v in keys["sede"]["values"]} >= {"São Paulo", "Campinas"}
        types = {i["type"] for i in a["indicators"]}
        assert {"reprodução", "contradição", "possível imitação", "pico de cobertura", "exploração ativa"} <= types
        imitation = next(i for i in a["indicators"] if i["type"] == "possível imitação")
        assert "aurora-redes-suporte.com" in imitation["text"]
        assert a["exposure"]["kev"] == 2 and a["exposure"]["ransomware"] == 1
        assert a["exposure"]["rows"][0]["cve"] == "CVE-2026-41001" and a["exposure"]["rows"][0]["epss"] == 0.91
        status = {r["id"]: r["status"] for r in a["requirements"]}
        assert status["perfil"] == "answered" and status["exposicao"] == "answered"
        assert status["presenca"] == "answered" and status["pir1"] in ("answered", "partial")
        assert a["ach"]["favored"] == 0
        assert any(j["likelihood"] == "quase certo" for j in a["judgments"])
        labels = {n["label"] for n in a["entities"]}
        assert "Titular Que Não Deve Aparecer" not in json.dumps(view, ensure_ascii=False)
        assert "AuroraOS" in labels and "CVE-2026-41001" in labels
        assert all(n["type"] != "pessoa" for n in a["entities"])
        report = view["report"]["content"]
        for heading in ("Conclusão principal (BLUF)", "Julgamentos-chave", "Requisitos de inteligência",
                        "Exposição a vulnerabilidades", "Contrainteligência", "Linha do tempo",
                        "Hipóteses concorrentes (ACH)", "Lacunas e próximos passos", "Metodologia e limites", "Fontes"):
            assert "## " + heading in report
        grades = {i["provider"]: i["grade"] for i in view["items"]}
        assert grades["kev"] == "A" and grades["wikidata"] == "C" and grades["hackernews"] == "D"
        assert grades["feed"] == "B"  # feed hospedado no domínio oficial declarado
        for item in view["items"]:
            assert sha(item["text"].encode()) == item["sha256"] or len(item["text"]) == 2000
        exported = client.get(f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}/export")
        assert exported.status_code == 200 and exported.json()["version"] == 3
        workspace = ok(client.get(f"{PREFIX}/projects/{started['project_id']}"))
        assert workspace["missions"][0]["id"] == started["mission_id"]
        assert any(op["kind"] == "intel" and op["status"] == "completed" for op in workspace["operations"])


def test_person_target_is_blocked_before_any_fact_is_stored(db):
    with session(db) as client:
        _, started = approve(client, dict(target="Pessoa Teste", target_type="organization",
                                          objective="Teste de bloqueio de pessoa como alvo."))
        drain(db)
        view = detail(client, started)
        assert view["status"] == "blocked" and "pessoa" in view["stop_reason"]
        assert view["items"] == [] and view["assessment"] is None
        assert "Pessoas não são alvo" in view["report"]["content"] or "pessoa" in view["report"]["content"]


@pytest.mark.parametrize("target,objective", [
    ("Quem é o dono da empresa", "Descobrir dados pessoais do dono."),
    ("Aurora Redes", "Encontrar o telefone e o endereço residencial do diretor."),
    ("Aurora Redes", "Escanear portas e enumerar serviços expostos da empresa."),
    ("Sr. Fulano", "Perfil da organização do senhor Fulano."),
])
def test_personal_and_offensive_scopes_are_refused_in_preview(db, target, objective):
    with session(db) as client:
        response = client.post(INTEL + "/plan", json=dict(target=target, target_type="organization", objective=objective))
        assert response.status_code == 422


def test_fingerprint_is_bound_to_the_plan_and_single_use(db):
    with session(db) as client:
        preview = ok(client.post(INTEL + "/plan", json=ORG))
        body = preview["request"] | {"fingerprint": preview["fingerprint"], "approved": True}
        for change in ({"max_rounds": 9}, {"domains": ["outro-dominio-ficticio.com"]}, {"approved": False},
                       {"sources": preview["request"]["sources"][:-1]}):
            assert client.post(INTEL + "/start", json=body | change).status_code in (403, 409)
        ok(client.post(INTEL + "/start", json=body))
        assert client.post(INTEL + "/start", json=body).status_code == 409


def test_own_asset_requires_txt_proof_and_reports_exposure(db):
    own = dict(target=replay.DOMAIN, target_type="own_asset", objective="Exposição do domínio próprio da empresa.",
               cadence_hours=0)
    with session(db) as client:
        assert client.post(INTEL + "/plan", json=own).status_code == 403
        asset = ok(client.post(INTEL + "/assets", json={"domain": "www." + replay.DOMAIN}))
        assert asset["domain"] == replay.DOMAIN and asset["record_value"].startswith("moki-verify=")
        ok(client.post(f"{INTEL}/assets/{asset['id']}/verify", json={}))
        preview, started = approve(client, own)
        assert {"dns", "ct", "headers"} <= set(preview["plan"]["sources"])
        drain(db)
        view = detail(client, started)
        assert view["status"] == "completed"
        texts = " ".join(i["text"] for i in view["assessment"]["indicators"])
        assert "não publica DMARC" in texts and "~all" in texts and "expira em" in texts
        assert "strict-transport-security" in texts and "nginx/1.18.0" in texts
        assert "expiram em até 14 dias" in texts
        status = {r["id"]: r["status"] for r in view["assessment"]["requirements"]}
        assert status["controle"] == "answered" and status["email"] == "answered"
        removed = client.delete(f"{INTEL}/assets/{asset['id']}")
        assert removed.status_code == 200


def test_unverified_domain_never_reaches_dns_ct_or_headers(db):
    with session(db) as client:
        body = dict(ORG, sources=["wikidata", "rdap", "dns"], feeds=[])
        assert client.post(INTEL + "/plan", json=body).status_code == 422


def test_monitoring_rounds_persist_and_alert_on_new_and_changed_items(db, monkeypatch):
    with session(db) as client:
        _, started = approve(client, dict(ORG, cadence_hours=1, max_rounds=2, sources=["kev", "feed"]))
        drain(db)
        view = detail(client, started)
        assert view["status"] == "active" and view["rounds"] == 1 and view["next_round"] > time.time() + 3000
        original = replay._kev

        def changed(url):
            response = original(url)
            data = json.loads(response.body)
            data["vulnerabilities"].append(dict(data["vulnerabilities"][0], cveID="CVE-2026-41999", dateAdded=replay._day(0)))
            data["vulnerabilities"][1]["shortDescription"] = "Path traversal now also allows writing files."
            return replay._json(url, data)

        monkeypatch.setattr(replay, "_kev", changed)
        with transaction(db, True) as handle:
            handle.execute("DELETE FROM intel_cache")
        ok(client.post(f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}/run", json={}))
        drain(db)
        view = detail(client, started)
        assert view["status"] == "completed" and view["rounds"] == 2
        kinds = {(a["kind"], a["severity"]) for a in view["alerts"]}
        assert ("novidade", "high") in kinds and ("alteração", "medium") in kinds
        assert any(h["number"] for h in view["history"])
        assert any(i.get("previous") for i in view["items"])
        assert len(view["log"]) == 2 and all(r["status"] == "completed" for r in view["log"])


def test_pause_resume_cancel_and_emergency_stop_rounds(db):
    with session(db) as client:
        _, started = approve(client, dict(ORG, cadence_hours=1, max_rounds=3, sources=["kev"]))
        base = f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}"
        ok(client.post(base + "/pause", json={}))
        drain(db)
        assert detail(client, started)["rounds"] == 0
        ok(client.post(base + "/resume", json={}))
        ok(client.post(PREFIX + "/emergency", json={"enabled": True}))
        assert missions.schedule(db) == 0
        ok(client.post(PREFIX + "/emergency", json={"enabled": False}))
        drain(db)
        assert detail(client, started)["rounds"] == 1
        assert client.post(base + "/resume", json={}).status_code == 409
        ok(client.post(base + "/cancel", json={}))
        view = detail(client, started)
        assert view["status"] == "cancelled" and view["next_round"] is None
        drain(db)
        assert detail(client, started)["rounds"] == 1


def test_round_survives_worker_crash_by_lease_expiry(db, monkeypatch):
    with session(db) as client:
        _, started = approve(client, dict(ORG, sources=["wikidata", "kev"]))
        missions.schedule(db)
        op = operations.claim(db)
        assert op and op["kind"] == "intel"
        # Simula a queda do worker logo após reservar a etapa.
        with transaction(db, True) as handle:
            handle.execute("UPDATE operations SET expires=0 WHERE id=?", (op["id"],))
        drain(db)
        view = detail(client, started)
        assert view["status"] == "completed" and view["rounds"] == 1
        assert view["assessment"]["profile"]


def test_request_ceiling_is_enforced_by_scheduler_and_per_request_gate(db):
    with session(db) as client:
        _, started = approve(client, dict(ORG, sources=["wikidata", "kev"]))
        with transaction(db, True) as handle:
            handle.execute("UPDATE intel_missions SET max_requests=1 WHERE id=?", (started["mission_id"],))
        drain(db)
        view = detail(client, started)
        assert view["rounds"] == 0 and view["requests"] == 0 and "Teto de consultas" in view["stop_reason"]

        _, started = approve(client, dict(ORG, target="Aurora Redes Brasil", sources=["wikidata", "kev"]))
        assert missions.schedule(db) == 1
        with transaction(db, True) as handle:
            handle.execute("UPDATE intel_missions SET max_requests=1 WHERE id=?", (started["mission_id"],))
        while operations.tick(db, 0):
            pass
        view = detail(client, started)
        notes = " ".join(n for r in view["log"] for n in r["notes"])
        assert view["requests"] == 1 and "Teto de consultas" in notes


def test_hourly_global_limit_defers_collection(db, monkeypatch):
    monkeypatch.setattr(missions, "MAX_PER_HOUR", 0)
    with session(db) as client:
        _, started = approve(client, dict(ORG, sources=["kev"]))
        drain(db)
        view = detail(client, started)
        assert view["requests"] == 0
        assert any("Limite global" in n for r in view["log"] for n in r["notes"]) or view["rounds"] == 0


def test_scope_tampering_stops_the_round(db):
    with session(db) as client:
        _, started = approve(client, dict(ORG, sources=["kev"]))
        with transaction(db, True) as handle:
            row = handle.execute("SELECT plan FROM intel_missions WHERE id=?", (started["mission_id"],)).fetchone()
            plan = json.loads(row[0])
            plan["tasks"][0]["params"]["terms"] = "Outra Empresa"
            handle.execute("UPDATE intel_missions SET plan=? WHERE id=?", (json.dumps(plan), started["mission_id"]))
        drain(db)
        view = detail(client, started)
        assert view["rounds"] == 0 or view["items"] == []
        with transaction(db) as handle:
            states = [r[0] for r in handle.execute("SELECT status FROM operations WHERE kind='intel'")]
        assert "failed" in states


def test_owner_ach_rating_and_reassessment_without_new_queries(db):
    with session(db) as client:
        _, started = approve(client, ORG)
        drain(db)
        base = f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}"
        view = detail(client, started)
        before = view["requests"]
        row = view["assessment"]["ach"]["rows"][0]
        ok(client.patch(base + "/ach", json={"item": row["item"], "hypothesis": 0, "rating": "I"}))
        assert client.patch(base + "/ach", json={"item": row["item"], "hypothesis": 4, "rating": "I"}).status_code == 422
        ok(client.post(base + "/reassess", json={}))
        view = detail(client, started)
        cell = next(r for r in view["assessment"]["ach"]["rows"] if r["item"] == row["item"])["cells"][0]
        assert cell == {"rating": "I", "origin": "proprietário"}
        assert view["requests"] == before


def test_disabled_source_blocks_preview_and_active_mission_blocks_disable(db):
    with session(db) as client:
        _, started = approve(client, dict(ORG, cadence_hours=24, max_rounds=2, sources=["kev"]))
        assert client.patch(PREFIX + "/tools/intel_kev", json={"enabled": False}).status_code == 409
        ok(client.post(f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}/cancel", json={}))
        ok(client.patch(PREFIX + "/tools/intel_kev", json={"enabled": False}))
        assert client.post(INTEL + "/plan", json=dict(ORG, sources=["kev"], feeds=[])).status_code == 403
        state = ok(client.get(PREFIX + "/state"))
        assert any(t["id"] == "intel_kev" and not t["enabled"] for t in state["tools"])
        assert not any(t["id"] == "nasa" for t in state["tools"])


def _docx(core_author="Maria Exemplo", comments=1, tracked=True):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("docProps/core.xml", f'''<?xml version="1.0"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>{core_author}</dc:creator><cp:lastModifiedBy>{core_author}</cp:lastModifiedBy><cp:revision>7</cp:revision></cp:coreProperties>''')
        z.writestr("docProps/app.xml", '<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Company>Empresa Exemplo</Company></Properties>')
        body = '<w:p><w:r><w:t>Servidor interno em 10.0.4.12 e arquivo-01.corp.</w:t></w:r></w:p>'
        if tracked:
            body += '<w:ins w:id="1"><w:r><w:t>texto inserido</w:t></w:r></w:ins>'
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
        if comments:
            z.writestr("word/comments.xml", '<?xml version="1.0"?><w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:comment w:id="0"><w:p/></w:comment></w:comments>')
    return buffer.getvalue()


def test_document_hygiene_reports_metadata_leaks_without_altering_files(db):
    from server.capabilities.hygiene import hygiene

    found = hygiene("relatorio.docx", _docx())
    titles = {f["title"] for f in found}
    assert {"Autoria nas propriedades do arquivo", "Comentários de revisão", "Alterações controladas não aceitas",
            "Endereços IP internos", "Nomes de máquinas internas", "Empresa ou gestor nas propriedades",
            "Histórico de revisões"} <= titles
    assert found[0]["severity"] == "high"
    html = hygiene("pagina.html", b'<html><!-- senha antiga em outro lugar --><meta name="generator" content="Gerador 1.0"><p>Contato: equipe@exemplo.com /Users/maria/docs</p></html>')
    assert {"Comentários no HTML", "Gerador declarado", "Endereços de e-mail no conteúdo",
            "Caminhos locais com nome de usuário"} <= {f["title"] for f in html}
    clean = hygiene("notas.txt", "Somente texto público sem contatos.".encode())
    assert clean == []


def test_hygiene_route_runs_in_isolated_parser_and_keeps_originals(db):
    with session(db) as client:
        project = ok(client.post(PREFIX + "/projects", json={"name": "Higiene", "goal": "Conferir metadados antes de publicar."}))
        base = f"{PREFIX}/projects/{project['id']}"
        data = _docx()
        doc = ok(client.post(base + "/documents", files={"file": ("proposta.docx", data)}))
        ok(client.post(base + "/documents", files={"file": ("nota.txt", "Contato: equipe@exemplo.com".encode())}))
        result = ok(client.get(base + "/hygiene"))
        by = {d["name"]: d for d in result["documents"]}
        assert {f["title"] for f in by["proposta.docx"]["findings"]} >= {"Comentários de revisão", "Autoria nas propriedades do arquivo"}
        assert by["nota.txt"]["findings"][0]["title"] == "Endereços de e-mail no conteúdo"
        original = client.get(f"{base}/documents/{doc['id']}/download")
        assert original.content == data


def test_backup_verification_covers_intel_items_and_assessments(db, tmp_path):
    from server import backup

    with session(db) as client:
        approve(client, dict(ORG, sources=["kev"], feeds=[]))
        drain(db)
    good = backup.create(db, tmp_path / "copias")
    assert good[0].is_file() and good[1]["projects"] == 1
    with transaction(db, True) as handle:
        handle.execute("UPDATE intel_items SET text=text || ' adulterado' WHERE number=1")
    with pytest.raises(ValueError, match="inteligência"):
        backup.create(db, tmp_path / "copias2")
    assert not list((tmp_path / "copias2").glob("moki-*.sqlite3"))


def test_tools_catalog_is_served_and_inert(db):
    with session(db) as client:
        data = ok(client.get(INTEL + "/tools"))
        assert data["execution_enabled"] is False
        ids = {t["id"] for t in data["tools"]}
        assert {"subfinder", "nuclei", "maigret", "nmap"} <= ids
        assert all("installed" in t and "api_only" in t for t in data["tools"])


def test_archive_is_curated_by_ai_and_managed_by_the_owner(db):
    with session(db) as client:
        _, started = approve(client, ORG)
        drain(db)
        base = f"{PREFIX}/projects/{started['project_id']}/intel/{started['mission_id']}"
        archive = detail(client, started)["archive"]
        assert archive, "a IA deveria guardar fontes A/B no acervo"
        assert all(a["origin"] == "ai" and a["item"] for a in archive)
        assert all(a["kind"] == "link" for a in archive)
        added = ok(client.post(base + "/archive", json=dict(kind="text", title="Anotação do analista", note="pista a seguir")))
        assert added["origin"] == "user" and added["kind"] == "text"
        assert any(a["id"] == added["id"] for a in detail(client, started)["archive"])
        assert client.delete(base + f"/archive/{added['id']}").status_code == 200
        assert all(a["id"] != added["id"] for a in detail(client, started)["archive"])


def test_deleting_a_mission_removes_its_archive_and_data(db):
    with session(db) as client:
        _, started = approve(client, ORG)
        drain(db)
        mid = started["mission_id"]
        base = f"{PREFIX}/projects/{started['project_id']}/intel/{mid}"
        assert detail(client, started)["archive"]
        assert client.delete(base).status_code == 200
        assert client.get(base).status_code == 404
        with transaction(db) as con:
            for table in ("intel_archive", "intel_items", "intel_assessments", "intel_alerts", "intel_rounds", "intel_access"):
                left = con.execute(f"SELECT count(*) FROM {table} WHERE mission_id=?", (mid,)).fetchone()[0]
                assert left == 0, f"{table} ainda tem linhas da missão apagada"
            assert con.execute("SELECT count(*) FROM calls").fetchone()[0] >= 0
