"""Endpoints autenticados instalados antes do conteúdo estático."""

from fastapi.responses import JSONResponse

from .. import contracts as c, operations
from ..db import audit, encode, insert, limit, now, transaction, uid
from . import planner, store


def register(app, path, prefix, scope, new_project):
    @app.post(prefix + "/web/plan")
    def web_plan(data: c.WebRequest):
        with transaction(path) as db:
            return planner.preview(db, data)

    @app.post(prefix + "/web/start")
    def web_start(data: c.WebStart):
        with transaction(path, True) as db:
            plan = planner.confirm(db, data)
            pid = plan["project_id"]
            if not pid:
                pid = new_project(
                    db,
                    c.Project(
                        name=("Pesquisa · " + (plan["terms"] or plan["question"]))[:80],
                        goal=plan["question"],
                    ),
                )["id"]
            operations.capacity(db, pid)
            limit(db, "reports", pid, 100)
            limit(db, "messages", pid, 399)
            cid = plan["conversation_id"]
            if not cid:
                limit(db, "conversations", pid, 60)
                cid = insert(db, "conversations", project_id=pid, title=plan["question"][:100])[
                    "id"
                ]
            oid = uid()
            steps = planner.steps(plan)
            steps[0]["scope_sha256"] = planner.scope_digest(
                pid, oid, cid, plan["question"], plan
            )
            op = insert(
                db,
                "operations",
                id=oid,
                project_id=pid,
                updated_at=now(),
                goal=plan["question"],
                kind="web",
                authorized=True,
                criteria="Registrar a origem de cada recorte, distinguir repetições, conferir citações e explicitar limites.",
                document_ids="[]",
                status="queued",
                steps=encode(steps),
            )
            db.execute(
                """INSERT INTO web_cases
                (project_id,operation_id,conversation_id,fingerprint,terms,providers,urls,synthesize)
                VALUES (?,?,?,?,?,?,?,?)""",
                (
                    pid,
                    op["id"],
                    cid,
                    data.fingerprint,
                    plan["terms"],
                    encode(plan["providers"]),
                    encode(plan["urls"]),
                    plan["synthesize"],
                ),
            )
            audit(
                db,
                pid,
                "Pesquisa pública autorizada",
                op["id"][:8]
                + " · "
                + str(len(plan["providers"]))
                + " índices e "
                + str(len(plan["urls"]))
                + " leituras",
            )
            return dict(project_id=pid, operation_id=op["id"], conversation_id=cid)

    endpoint = scope + "/web/{oid}"
    source = endpoint + "/sources/{rid}"

    @app.post(source + "/save")
    def web_save(pid: str, oid: str, rid: str, data: c.Input):
        with transaction(path, True) as db:
            return store.save(db, pid, oid, rid)

    @app.patch(source)
    def web_review(pid: str, oid: str, rid: str, data: c.WebNote):
        with transaction(path, True) as db:
            return store.review(db, pid, oid, rid, data)

    @app.get(endpoint + "/export")
    def web_export(pid: str, oid: str):
        with transaction(path) as db:
            document = store.export(db, pid, oid)
            return JSONResponse(
                document,
                headers={
                    "Content-Disposition": 'attachment; filename="moki-web-'
                    + oid[:8]
                    + '.json"'
                },
            )
