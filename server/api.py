"""Controlador HTTP. Os serviços de domínio não recebem credenciais de sessão."""

import asyncio
import os
import sqlite3
import threading
from datetime import date
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import contracts as c
from . import isolation, models, operations, source
from . import knowledge as k
from .discovery import planner as web_planner, routes as web_routes
from .intel import missions as intel_missions, routes as intel_routes
from .access import ADDRESS, COOKIE, MAX_UPLOAD, Guard, Sessions
from .access import PREFIX as A
from .capabilities import CATALOG, EXTENSIONS
from .db import (
    DB,
    ROOT,
    Problem,
    audit,
    enabled,
    initialize,
    insert,
    limit,
    now,
    one,
    project,
    rows,
    sha,
    transaction,
)

P = A + "/projects"
S = P + "/{pid}"
PARSERS = threading.BoundedSemaphore(2)


def new_project(db, data):
    if db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] >= 80:
        raise Problem(409, "Limite de projetos atingido.")
    record = insert(db, "projects", updated_at=now(), archived=False, **data.model_dump())
    audit(db, record["id"], "Projeto criado", "Espaço independente")
    return record


def demo_sources():
    sources = {
        "boletim.txt": """Caso fictício para demonstração. Acompanhamento ambiental do litoral.
2026-11-02 — Instituto Aurora coordena Projeto Horizonte.
2026-11-07 — Fundação Lume financia Projeto Horizonte.
2026-11-09 — Projeto Horizonte publicou Boletim Farol.
O boletim prevê a segunda coleta em 18 de novembro.
Hipótese: o atraso na entrega dos sensores pode afetar a segunda coleta.""",
        "ata.md": """# Reunião de campo · exemplo fictício
2026-11-11 — Laboratório Maré apoia Projeto Horizonte.
2026-11-12 — Instituto Aurora publicou Relatório Enseada.
A equipe aguarda os sensores. A ata indica 21 de novembro para a segunda coleta.
Hipótese: a ata reflete um calendário atualizado. Confirmar com a coordenação.""",
        "headers.json": """{"transport":"https","headers":{"Content-Security-Policy":"default-src 'self'","Strict-Transport-Security":"max-age=0","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"}}""",
    }
    return [
        (name, data.encode(), isolation.extract(name, data.encode()))
        for name, data in sources.items()
    ]


def create_app(path=DB, address=ADDRESS, frontend=ROOT / "web/dist"):
    initialize(path)
    sessions = Sessions(path)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Guard, access=sessions, address=address)

    @app.exception_handler(Problem)
    async def problem(_, exc):
        return JSONResponse({"detail": exc.detail}, exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        return JSONResponse(
            {"detail": "Revise os campos, formatos e limites. Remova possíveis credenciais."},
            422,
        )

    @app.exception_handler(sqlite3.Error)
    async def failure(_, exc):
        return JSONResponse(
            {"detail": "Banco ocupado ou indisponível. Confira o espaço em disco."}, 503
        )

    @app.get("/moki/health")
    def health():
        return {"service": "moki", "version": 3}

    @app.post(A + "/session")
    def login(data: c.Login, response: Response):
        value = sessions.exchange(data.token)
        response.set_cookie(
            COOKIE,
            value,
            httponly=True,
            samesite="strict",
            path="/moki/",
            max_age=43200,
        )
        return {"ok": True}

    @app.post(A + "/logout")
    def logout(request: Request, response: Response):
        sessions.logout(request.cookies.get(COOKIE, ""))
        response.delete_cookie(COOKIE, path="/moki/")
        return {"ok": True}

    @app.get(A + "/state")
    def state():
        providers = models.available(path)
        with transaction(path) as db:
            projects = rows(db, "SELECT * FROM projects ORDER BY updated_at DESC,rowid DESC")
            for p in projects:
                p["archived"] = bool(p["archived"])
            settings = operations.config(db)
            tools = [
                {
                    **item,
                    "enabled": settings.get(item["id"], item["status"] == "available"),
                }
                for item in CATALOG
                if item["id"] not in ("gdelt", "nasa")
            ] + web_planner.tools(settings) + intel_missions.tools(settings)
            budget = models.budget(db)
            if models.canonical(path):
                try:
                    models.protect_ledger(db, models.ANCHOR)
                except (OSError, ValueError, Problem):
                    budget["blocked_reason"] = (
                        "Não foi possível conferir o histórico de reservas. Reconcilie os registros antes de novos envios."
                    )
                if date.today() > models.PRICE_UNTIL:
                    budget["blocked_reason"] = (
                        "A tabela de preços expirou. Revise o preço vigente antes de liberar a OpenAI."
                    )
                elif (
                    round((budget["spent"] + budget["reserved"]) * models.NANO) + models.RESERVE
                    > models.LIMIT
                ):
                    budget["blocked_reason"] = (
                        "O saldo operacional não comporta a reserva máxima. A conversa com IA local continua disponível."
                    )
                if "blocked_reason" in budget:
                    providers["openai"] = False
            if isolation.CONTAINER:
                budget["blocked_reason"] = (
                    "A instalação Docker não tem acesso ao provedor pago ou à chave do Mac."
                )
            return dict(
                container=isolation.CONTAINER,
                web=web_planner.inventory(settings),
                projects=projects,
                queue=operations.queue_summary(db),
                controls=rows(
                    db,
                    """SELECT id,event,detail,created_at FROM activity
                    WHERE project_id IS NULL ORDER BY rowid DESC LIMIT 12""",
                ),
                emergency=bool(one(db, "SELECT emergency FROM control")["emergency"]),
                models=providers,
                models_info={"local": models.LOCAL, "openai": models.PAID},
                extensions=EXTENSIONS,
                tools=tools,
                budget=budget,
                resources=dict(
                    database_bytes=db.execute("PRAGMA page_count").fetchone()[0]
                    * db.execute("PRAGMA page_size").fetchone()[0],
                    documents_bytes=db.execute(
                        "SELECT coalesce(sum(size),0) FROM documents"
                    ).fetchone()[0],
                    documents=db.execute("SELECT count(*) FROM documents").fetchone()[0],
                    active=db.execute(
                        "SELECT count(*) FROM operations WHERE status IN ('running','queued')"
                    ).fetchone()[0],
                    paused=db.execute(
                        "SELECT count(*) FROM operations WHERE status='paused'"
                    ).fetchone()[0],
                    processing_ms=db.execute(
                        "SELECT coalesce(sum(elapsed_ms),0) FROM calls"
                    ).fetchone()[0],
                ),
            )

    @app.patch(A + "/tools/{key}")
    def switch(key: str, data: c.Switch):
        with transaction(path, True) as db:
            operations.switch(db, key, data.enabled)
            return {"enabled": data.enabled}

    @app.get(A + "/events")
    async def events(request: Request):
        async def stream():
            last = None
            n = 0
            while (
                sessions.valid(request.cookies.get(COOKIE, ""))
                and not await request.is_disconnected()
            ):
                with transaction(path) as db:
                    revision = db.execute("SELECT revision FROM control").fetchone()[0]
                if last != revision:
                    yield "data: refresh\n\n"
                elif n % 20 == 0:
                    yield ": online\n\n"
                last = revision
                n += 1
                await asyncio.sleep(0.5)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.post(A + "/emergency")
    def stop(data: c.Switch):
        with transaction(path, True) as db:
            operations.emergency(db, data.enabled)
        return {"enabled": data.enabled}

    @app.post(P)
    def create(data: c.Project):
        with transaction(path, True) as db:
            return new_project(db, data)

    @app.post(A + "/demo")
    def demo():
        # Base fictícia somente para a suíte de testes. O app principal não oferece roteiro de exemplo.
        if os.environ.get("MOKI_TEST_SEED") != "1":
            raise Problem(404, "Recurso indisponível.")
        with transaction(path) as db:
            epoch = enabled(db)
        with PARSERS:
            sources = demo_sources()
        with transaction(path, True) as db:
            if epoch != enabled(db):
                raise Problem(409, "Criação do exemplo interrompida.")
            item = new_project(
                db,
                c.Project(
                    name="Horizonte · Exemplo",
                    goal="Comparar as fontes sobre a segunda coleta e identificar quem financia o projeto.",
                    instructions="Este é um caso fictício. Diferencie as datas previstas das confirmadas e cite as fontes.",
                ),
            )
            pid = item["id"]
            ids = [
                k.add_file(db, pid, name, b, t, "Laboratório local · exemplo fictício")
                for name, b, t in sources
            ]
            insert(db, "conversations", project_id=pid, title="Leitura das fontes")
            operations.create(
                db,
                pid,
                c.Operation(
                    goal="Comparar o calendário da coleta e mapear as organizações envolvidas",
                    kind="research",
                    criteria="Ler as duas fontes, localizar datas e relacionar as entidades citadas.",
                    document_ids=ids[:2],
                ),
            )
            return item

    @app.get(S)
    def workspace(pid: str):
        with transaction(path) as db:
            return k.workspace(db, pid)

    @app.patch(S)
    def edit(pid: str, data: c.Edit):
        with transaction(path, True) as db:
            fields = data.model_dump(exclude_none=True)
            project(db, pid, fields != {"archived": False})
            if (
                fields.get("archived")
                and db.execute(
                    """SELECT 1 FROM operations WHERE project_id=?
                    AND status IN ('running','paused','queued') UNION SELECT 1 FROM calls WHERE project_id=? AND state='reserved'""",
                    (pid, pid),
                ).fetchone()
            ):
                raise Problem(409, "Conclua ou cancele atividades antes de arquivar.")
            if fields:
                db.execute(
                    "UPDATE projects SET "
                    + ",".join(f"{key}=?" for key in fields)
                    + " WHERE id=?",
                    (*fields.values(), pid),
                )
                audit(db, pid, "Projeto atualizado", ", ".join(fields))
            return project(db, pid)

    @app.post(S + "/sources/nasa")
    def nasa(pid: str, data: c.Input):
        # Importação da V1 mantida para bases antigas e testes. A interface da V3 usa missões.
        if os.environ.get("MOKI_TEST_SEED") != "1":
            raise Problem(404, "Use uma missão de inteligência com feeds oficiais.")
        with PARSERS:
            return source.collect(path, pid)

    @app.post(S + "/documents")
    def upload(pid: str, file: UploadFile = File(...), source: str = Form("", max_length=500)):
        with transaction(path) as db:
            project(db, pid, True)
            epoch = enabled(db)
        try:
            source = c.safe(source.strip())
        except ValueError:
            raise Problem(422, "Origem inválida.") from None
        data = file.file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise Problem(413, "Limite de 4 MiB por arquivo.")
        name = file.filename or ""
        with PARSERS:
            text = isolation.extract(name, data)
        with transaction(path, True) as db:
            project(db, pid, True)
            if epoch != enabled(db):
                raise Problem(409, "Importação interrompida.")
            return {"id": k.add_file(db, pid, name, data, text, source or "Importação local")}

    @app.get(S + "/documents/{did}")
    def doc(pid: str, did: str):
        with transaction(path) as db:
            return one(
                db,
                "SELECT id,name,size,source,sha256,created_at,text,substr(text,1,500) AS preview FROM documents WHERE project_id=? AND id=?",
                pid,
                did,
            )

    @app.get(S + "/documents/{did}/download")
    def download(pid: str, did: str):
        with transaction(path) as db:
            record = one(
                db,
                "SELECT name,data,sha256 FROM documents WHERE project_id=? AND id=?",
                pid,
                did,
            )
            if sha(record["data"]) != record["sha256"]:
                raise Problem(409, "Falha de integridade.")
            return Response(
                record["data"],
                media_type="application/octet-stream",
                headers={
                    "Content-Disposition": "attachment; filename*=UTF-8''"
                    + quote(record["name"], safe="")
                },
            )

    @app.post(S + "/memory")
    def remember(pid: str, data: c.Note):
        with transaction(path, True) as db:
            project(db, pid, True)
            limit(db, "memory", pid, 80)
            row = insert(db, "memory", project_id=pid, content=data.content)
            audit(db, pid, "Memória adicionada", row["id"][:8])
            return row

    @app.delete(S + "/memory/{mid}")
    def forget(pid: str, mid: str):
        with transaction(path, True) as db:
            project(db, pid, True)
            if not db.execute(
                "DELETE FROM memory WHERE id=? AND project_id=?", (mid, pid)
            ).rowcount:
                raise Problem(404, "Memória não encontrada.")
            audit(db, pid, "Memória removida", mid[:8])
            return {"ok": True}

    @app.post(S + "/evidence")
    def finding(pid: str, data: c.Evidence):
        with transaction(path, True) as db:
            project(db, pid, True)
            limit(db, "evidence", pid, 1000)
            item = k.add_evidence(db, pid, data.model_dump())
            audit(db, pid, "Evidência registrada", item["id"][:8])
            return item

    @app.post(S + "/relations")
    def relation(pid: str, data: c.Relation):
        with transaction(path, True) as db:
            project(db, pid, True)
            limit(db, "relations", pid, 1000)
            item = k.add_relation(db, pid, data.model_dump())
            audit(db, pid, "Relação criada", item["id"][:8])
            return item

    @app.post(S + "/reports")
    def report(pid: str, data: c.Report):
        with transaction(path, True) as db:
            project(db, pid, True)
            limit(db, "reports", pid, 100)
            return k.report(db, pid, data.title)

    @app.post(S + "/conversations")
    def conversation(pid: str, data: c.Conversation):
        with transaction(path, True) as db:
            project(db, pid, True)
            limit(db, "conversations", pid, 60)
            row = insert(db, "conversations", project_id=pid, title=data.title)
            audit(db, pid, "Conversa criada", row["id"][:8])
            return {**row, "messages": []}

    @app.post(S + "/preview")
    def preview(pid: str, data: c.Preview):
        return models.preview(path, pid, data.conversation_id, data.content)

    @app.post(S + "/conversations/{cid}/messages")
    def message(pid: str, cid: str, data: c.Chat):
        return models.reply(path, pid, cid, data)

    @app.post(S + "/operations")
    def operation(pid: str, data: c.Operation):
        with transaction(path, True) as db:
            return operations.create(db, pid, data)

    @app.post(S + "/operations/{oid}/{action}")
    def signal(pid: str, oid: str, action: str):
        with transaction(path, True) as db:
            operations.signal(db, pid, oid, action)
            return {"ok": True}

    web_routes.register(app, path, A, S, new_project)
    intel_routes.register(app, path, A, S, new_project)
    app.mount(
        "/moki",
        StaticFiles(directory=frontend, html=True, check_dir=False),
        name="web",
    )
    return app
