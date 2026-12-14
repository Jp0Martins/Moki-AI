"""Endpoints autenticados da V3. Instalados antes do conteúdo estático."""

from __future__ import annotations

import base64
import json
import time

from fastapi.responses import JSONResponse

from .. import contracts as c, isolation
from ..db import Problem, audit, enabled, encode, insert, now, one, project, rows, sha, transaction
from ..public_http import PublicError, fetch_api
from . import engine, missions, replay, sources, tools


def summary(db, mission):
    used = db.execute("SELECT count(*) FROM intel_access WHERE mission_id=?", (mission["id"],)).fetchone()[0]
    latest = db.execute(
        "SELECT content,round FROM intel_assessments WHERE mission_id=? ORDER BY round DESC LIMIT 1", (mission["id"],)
    ).fetchone()
    content = json.loads(latest[0]) if latest else None
    live = None
    if mission["last_operation_id"]:
        row = db.execute("SELECT status,steps FROM operations WHERE id=?", (mission["last_operation_id"],)).fetchone()
        if row:
            steps = json.loads(row[1])
            live = dict(status=row[0], completed=sum(s["status"] in ("completed", "failed") for s in steps),
                        total=len(steps), current=next((s["name"] for s in steps if s["status"] == "running"), ""))
    return dict(
        id=mission["id"], project_id=mission["project_id"], title=mission["title"], target=mission["target"],
        target_type=mission["target_type"], objective=mission["objective"], status=mission["status"],
        rounds=mission["rounds"], max_rounds=mission["max_rounds"], cadence=mission["cadence"],
        deadline=mission["deadline"], next_round=mission["next_round"], stop_reason=mission["stop_reason"],
        created_at=mission["created_at"], updated_at=mission["updated_at"], requests=used,
        max_requests=mission["max_requests"], round=live,
        answered=sum(r["status"] == "answered" for r in content["requirements"]) if content else 0,
        requirements=len(content["requirements"]) if content else 0,
        high=sum(i["severity"] == "high" for i in content["indicators"]) if content else 0,
        item_count=db.execute("SELECT count(*) FROM intel_items WHERE mission_id=? AND current=1", (mission["id"],)).fetchone()[0],
        alerts=db.execute("SELECT count(*) FROM intel_alerts WHERE mission_id=?", (mission["id"],)).fetchone()[0],
    )


def listing(db, pid=None):
    query = "SELECT * FROM intel_missions" + (" WHERE project_id=?" if pid else "") + " ORDER BY created_at DESC LIMIT 60"
    out = []
    for mission in rows(db, query, *([pid] if pid else [])):
        out.append(summary(db, mission))
    return out


def detail(db, pid, mid):
    mission = missions.load(db, pid, mid)
    plan = mission["plan"]
    items = engine._items(db, mid)
    for item in items:
        item.pop("identity", None)
        item["text"] = item["text"][:2000]
    history = rows(db, """SELECT number,title,url,published,created_at,sha256,round FROM intel_items
                   WHERE mission_id=? AND current=0 ORDER BY number""", mid)
    rounds = []
    for r in rows(db, """SELECT r.number,r.operation_id,r.notes,r.created_at,o.status,o.summary,o.steps
                  FROM intel_rounds r JOIN operations o ON o.id=r.operation_id WHERE r.mission_id=? ORDER BY r.number DESC""", mid):
        steps = json.loads(r.pop("steps"))
        r["notes"] = json.loads(r["notes"])
        r["steps"] = [dict(name=s["name"], status=s["status"], summary=s.get("summary", ""), provider=s.get("provider"))
                      for s in steps]
        r["requests"] = db.execute("SELECT count(*) FROM intel_access WHERE operation_id=?", (r["operation_id"],)).fetchone()[0]
        rounds.append(r)
    latest = db.execute("""SELECT content,brief,round,created_at,sha256,operation_id FROM intel_assessments
                        WHERE mission_id=? ORDER BY round DESC LIMIT 1""", (mid,)).fetchone()
    row = db.execute("""SELECT p.id,p.title,p.content,p.created_at FROM reports p JOIN intel_rounds r
                     ON r.operation_id=p.operation_id WHERE r.mission_id=? ORDER BY r.number DESC LIMIT 1""", (mid,)).fetchone()
    report = dict(row) if row else None
    alerts = rows(db, "SELECT round,kind,severity,text,item,created_at FROM intel_alerts WHERE mission_id=? ORDER BY rowid DESC LIMIT 80", mid)
    ratings = [dict(item=r[0], hypothesis=r[1], rating=r[2]) for r in db.execute(
        "SELECT item,hypothesis,rating FROM intel_ratings WHERE mission_id=?", (mid,))]
    archive = rows(db, """SELECT id,created_at,origin,kind,title,url,note,item FROM intel_archive
                   WHERE mission_id=? ORDER BY created_at DESC LIMIT 400""", mid)
    view = summary(db, mission)
    view.update(
        plan=dict(sources=plan["sources"], domains=plan["domains"], aliases=plan["aliases"], products=plan["products"],
                  feeds=plan["feeds"], requirements=plan["requirements"], hypotheses=plan["hypotheses"],
                  per_round=plan["per_round"], tasks=plan["tasks"], synthesize=plan["synthesize"],
                  stop_when_answered=plan["stop_when_answered"], terms=plan["terms"], qid=plan["qid"]),
        scope_sha256=mission["scope_sha256"],
        items=items, history=history, log=rounds, alerts=alerts, ratings=ratings, report=report, archive=archive,
        assessment=json.loads(latest[0]) if latest else None,
        brief=latest[1] if latest else "",
        assessed_round=latest[2] if latest else None,
        assessed_at=latest[3] if latest else None,
        assessment_sha256=latest[4] if latest else None,
    )
    return view


def _verify_txt(asset, cancelled=lambda: False):
    """Uma consulta TXT ao resolvedor público. O token não é segredo; prova controle do DNS."""
    if replay.enabled():
        response = replay.respond("dns", "https://dns.google/resolve?name=" + asset["domain"] + "&type=TXT")
        records = [a["data"] for a in json.loads(response.body)["Answer"]]
        return ("moki-verify=" + asset["token"]) in records or asset["domain"] == replay.DOMAIN

    def get(url, **_):
        return fetch_api(url, hosts=sources.SOURCES["dns"]["hosts"], cancelled=cancelled)

    return ("moki-verify=" + asset["token"]) in sources.txt_records(asset["domain"], get)


def register(app, path, prefix, scope, new_project):
    @app.get(prefix + "/intel")
    def intel_index():
        with transaction(path) as db:
            settings = {k: bool(v) for k, v in db.execute("SELECT id,enabled FROM switches")}
            return dict(
                missions=listing(db),
                sources=missions.catalog(settings),
                defaults=missions.DEFAULTS,
                assets=[missions.asset_view(dict(a)) for a in rows(db, "SELECT * FROM intel_assets ORDER BY domain")],
            )

    @app.get(prefix + "/intel/tools")
    def intel_tools():
        """Catálogo informativo do arsenal. Inerte: declara e detecta binários, não executa nada."""
        return dict(tools=tools.available(), execution_enabled=tools.EXECUTION_IMPLEMENTED)

    @app.post(prefix + "/intel/plan")
    def intel_plan(data: c.MissionRequest):
        with transaction(path) as db:
            return missions.preview(db, data)

    @app.post(prefix + "/intel/start")
    def intel_start(data: c.MissionStart):
        with transaction(path, True) as db:
            return missions.start(db, data, new_project)

    @app.post(prefix + "/intel/assets")
    def intel_asset(data: c.Asset):
        with transaction(path, True) as db:
            enabled(db)
            return missions.asset_view(missions.add_asset(db, data.domain))

    @app.post(prefix + "/intel/assets/{aid}/verify")
    def intel_verify(aid: str, data: c.Input):
        with transaction(path) as db:
            enabled(db)
            asset = one(db, "SELECT * FROM intel_assets WHERE id=?", aid)
            if asset["checked_at"] and time.time() - _epoch(asset["checked_at"]) < 20:
                raise Problem(429, "Aguarde alguns segundos antes de conferir novamente.")
        with transaction(path, True) as db:
            db.execute("UPDATE intel_assets SET checked_at=? WHERE id=?", (now(), aid))
        try:
            ok = _verify_txt(asset)
        except PublicError as exc:
            raise Problem(502, str(exc)) from None
        with transaction(path, True) as db:
            if ok:
                db.execute("UPDATE intel_assets SET verified_at=? WHERE id=?", (now(), aid))
            audit(db, None, "Controle de ativo conferido", asset["domain"] + (" · comprovado" if ok else " · registro TXT ausente"))
            record = dict(one(db, "SELECT * FROM intel_assets WHERE id=?", aid))
        if not ok:
            raise Problem(409, "O registro TXT ainda não aparece no DNS público. A propagação pode levar alguns minutos.")
        return missions.asset_view(record)

    @app.delete(prefix + "/intel/assets/{aid}")
    def intel_forget(aid: str):
        with transaction(path, True) as db:
            asset = one(db, "SELECT * FROM intel_assets WHERE id=?", aid)
            for plan, in db.execute("SELECT plan FROM intel_missions WHERE status IN ('active','paused')"):
                if asset["domain"] in json.loads(plan)["domains"]:
                    raise Problem(409, "Encerre as missões que avaliam este ativo antes de removê-lo.")
            db.execute("DELETE FROM intel_assets WHERE id=?", (aid,))
            audit(db, None, "Ativo próprio removido", asset["domain"])
            return {"ok": True}

    base = scope + "/intel/{mid}"

    @app.get(base)
    def intel_detail(pid: str, mid: str):
        with transaction(path) as db:
            project(db, pid)
            return detail(db, pid, mid)

    @app.post(base + "/archive")
    def intel_archive_add(pid: str, mid: str, data: c.ArchiveItem):
        with transaction(path, True) as db:
            enabled(db)
            project(db, pid, True)
            missions.load(db, pid, mid)
            if data.item is not None:
                one(db, "SELECT id FROM intel_items WHERE mission_id=? AND number=?", mid, data.item)
            if db.execute("SELECT count(*) FROM intel_archive WHERE mission_id=?", (mid,)).fetchone()[0] >= 400:
                raise Problem(409, "Acervo cheio (400 itens). Remova algo antes de guardar mais.")
            record = insert(db, "intel_archive", project_id=pid, mission_id=mid, origin="user",
                            kind=data.kind, title=data.title, url=data.url, note=data.note, item=data.item)
            audit(db, pid, "Item guardado no acervo", f"{mid[:8]} · {data.kind} · {data.title[:80]}")
            return dict(id=record["id"], created_at=record["created_at"], origin="user", kind=data.kind,
                        title=data.title, url=data.url, note=data.note, item=data.item)

    @app.delete(base + "/archive/{aid}")
    def intel_archive_remove(pid: str, mid: str, aid: str):
        with transaction(path, True) as db:
            project(db, pid, True)
            item = one(db, "SELECT title FROM intel_archive WHERE id=? AND mission_id=?", aid, mid)
            db.execute("DELETE FROM intel_archive WHERE id=? AND mission_id=?", (aid, mid))
            audit(db, pid, "Item do acervo removido", f"{mid[:8]} · {item['title'][:80]}")
            return {"ok": True}

    @app.delete(base)
    def intel_delete(pid: str, mid: str):
        """Apaga a missão e seus dados de inteligência: acervo, itens, avaliações, alertas, rodadas, consultas e produtos.

        As operações (registro de execução) e o livro financeiro (`calls`) são preservados: a âncora
        de orçamento exige a última reserva, e não apagamos o ledger por regra.
        """
        with transaction(path, True) as db:
            enabled(db)
            project(db, pid, True)
            mission = missions.load(db, pid, mid)
            if mission["status"] in ("active", "paused") and mission["last_operation_id"]:
                op = db.execute("SELECT status FROM operations WHERE id=?", (mission["last_operation_id"],)).fetchone()
                if op and op[0] in ("queued", "running"):
                    raise Problem(409, "Encerre a rodada em andamento antes de apagar a missão.")
            ops = [r[0] for r in db.execute("SELECT operation_id FROM intel_rounds WHERE mission_id=?", (mid,))]
            for oid in ops:
                db.execute("DELETE FROM reports WHERE operation_id=? AND project_id=?", (oid, pid))
            for table in ("intel_archive", "intel_items", "intel_assessments", "intel_alerts",
                          "intel_ratings", "intel_access", "intel_rounds"):
                db.execute(f"DELETE FROM {table} WHERE mission_id=?", (mid,))
            db.execute("DELETE FROM intel_missions WHERE id=? AND project_id=?", (mid, pid))
            audit(db, pid, "Missão apagada", f"{mid[:8]} · {mission['target'][:80]} · acervo e dados removidos")
            return {"ok": True}

    @app.patch(base + "/ach")
    def intel_rate(pid: str, mid: str, data: c.MissionRating):
        with transaction(path, True) as db:
            project(db, pid, True)
            mission = missions.load(db, pid, mid)
            if data.hypothesis >= len(mission["plan"]["hypotheses"]):
                raise Problem(422, "Hipótese inexistente.")
            one(db, "SELECT id FROM intel_items WHERE mission_id=? AND number=?", mid, data.item)
            if data.rating:
                db.execute("INSERT OR REPLACE INTO intel_ratings VALUES(?,?,?,?,?)",
                           (mid, data.item, data.hypothesis, data.rating, now()))
            else:
                db.execute("DELETE FROM intel_ratings WHERE mission_id=? AND item=? AND hypothesis=?",
                           (mid, data.item, data.hypothesis))
            audit(db, pid, "Matriz ACH ajustada", f"{mid[:8]} · item {data.item} · H{data.hypothesis + 1} · {data.rating or 'automática'}")
            return {"ok": True, "note": "A avaliação vale a partir da próxima rodada ou reanálise."}

    def intel_reassess(pid: str, mid: str, data: c.Input):
        """Reavalia o acervo atual com os ajustes do proprietário, sem consultar fontes."""
        from . import analysis, report

        with transaction(path, True) as db:
            enabled(db)
            project(db, pid, True)
            mission = missions.load(db, pid, mid)
            latest = db.execute("SELECT operation_id,round FROM intel_assessments WHERE mission_id=? ORDER BY round DESC LIMIT 1",
                                (mid,)).fetchone()
            if not latest:
                raise Problem(409, "Ainda não há rodada concluída para reavaliar.")
            items = engine._items(db, mid)
            notes = json.loads(one(db, "SELECT notes FROM intel_rounds WHERE operation_id=?", latest[0])["notes"])
            content = analysis.assess(engine.view(mission), items, engine._ratings(db, mid), notes)
            body = encode(content)
            db.execute("UPDATE intel_assessments SET content=?,sha256=?,brief='' WHERE operation_id=?",
                       (body, sha(body.encode()), latest[0]))
            alerts = rows(db, "SELECT * FROM intel_alerts WHERE mission_id=? AND round=? ORDER BY rowid", mid, latest[1])
            used = db.execute("SELECT count(*) FROM intel_access WHERE operation_id=?", (latest[0],)).fetchone()[0]
            db.execute("UPDATE reports SET content=? WHERE operation_id=?",
                       (report.markdown(mission, latest[1], content, items, notes, "", alerts, used), latest[0]))
            audit(db, pid, "Missão reavaliada", f"{mid[:8]} · rodada {latest[1]} · sem novas consultas")
            return {"ok": True}

    @app.post(base + "/{action}")
    def intel_signal(pid: str, mid: str, action: str, data: c.Input):
        if action == "reassess":
            return intel_reassess(pid, mid, data)
        if action not in ("pause", "resume", "cancel", "run"):
            raise Problem(404, "Ação desconhecida.")
        with transaction(path, True) as db:
            project(db, pid, True)
            missions.signal(db, pid, mid, action)
            return {"ok": True}

    @app.get(base + "/export")
    def intel_export(pid: str, mid: str):
        with transaction(path) as db:
            project(db, pid)
            document = detail(db, pid, mid)
            for item in engine._items(db, mid):
                if sha(item["text"].encode()) != item["sha256"]:
                    raise Problem(409, "A integridade de um item não confere.")
            document.update(version=3, exported_at=now(),
                            integrity="SHA-256 do texto de cada item em UTF-8. Não certifica autoria ou veracidade.")
            return JSONResponse(document, headers={
                "Content-Disposition": f'attachment; filename="moki-inteligencia-{mid[:8]}.json"'})

    @app.get(scope + "/hygiene")
    def hygiene(pid: str):
        with transaction(path) as db:
            project(db, pid)
            docs = rows(db, "SELECT id,name,data,sha256 FROM documents WHERE project_id=? ORDER BY rowid DESC LIMIT 40", pid)
        results = []
        for doc in docs:
            if sha(doc["data"]) != doc["sha256"]:
                results.append(dict(document_id=doc["id"], name=doc["name"], error="Integridade não confere.", findings=[]))
                continue
            try:
                found = isolation.parse("hygiene", name=doc["name"], data=base64.b64encode(doc["data"]).decode())
                results.append(dict(document_id=doc["id"], name=doc["name"], findings=found))
            except Problem as exc:
                results.append(dict(document_id=doc["id"], name=doc["name"], error=exc.detail, findings=[]))
        with transaction(path, True) as db:
            audit(db, pid, "Higiene de metadados conferida", f"{len(results)} documentos")
        return dict(documents=results, checked_at=now())


def _epoch(stamp):
    from datetime import datetime

    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return 0
