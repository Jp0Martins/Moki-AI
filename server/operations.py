"""Fila transacional por checkpoints. Ferramentas puras nunca detêm o lock de escrita."""

import json
import time
from threading import Event

from . import knowledge, models, plan
from .db import (
    DB,
    Problem,
    audit,
    enabled,
    encode,
    insert,
    limit,
    now,
    one,
    project,
    transaction,
    uid,
)
from .isolation import parse
from .discovery import planner as web_planner, service as web_service
from .intel import engine as intel_engine, missions as intel_missions

LEASE_SECONDS = 25
STEP_INTERVAL = 1.2
LIVE = ("queued", "running", "paused")


SWITCHES = plan.SWITCHES


def config(db):
    return {k: bool(v) for k, v in db.execute("SELECT id,enabled FROM switches")}


def switch(db, key, value):
    if key.startswith("web_"):
        return web_planner.switch(db, key, value)
    if key.startswith("intel_"):
        return intel_missions.switch(db, key, value)
    if key not in SWITCHES:
        raise Problem(403, "Ferramenta fora da lista configurável.")
    if not value:
        kind = "research" if key in ("research", "compare") else "security"
        if db.execute(
            "SELECT 1 FROM operations WHERE kind=? AND status IN ('running','queued','paused')",
            (kind,),
        ).fetchone():
            raise Problem(
                409,
                "Conclua ou cancele as operações desta categoria antes de desativar.",
            )
    db.execute(
        "INSERT INTO switches VALUES(?,?) ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
        (key, value),
    )
    audit(db, None, "Ferramenta configurada", key + (" ativa" if value else " desativada"))


def queue_summary(db):
    """Somente o progresso global. Os detalhes continuam no espaço do projeto."""
    result = []
    for row in db.execute(
        """SELECT id,project_id,kind,status,steps FROM operations
        WHERE status IN ('queued','running','paused') ORDER BY updated_at DESC,rowid DESC LIMIT 16"""
    ):
        item = dict(row)
        steps = json.loads(item.pop("steps"))
        item.update(completed=sum(s["status"] == "completed" for s in steps), total=len(steps))
        result.append(item)
    return result


def capacity(db, pid):
    enabled(db)
    project(db, pid, True)
    limit(db, "operations", pid, 80)
    if (
        db.execute(
            "SELECT count(*) FROM operations WHERE status IN ('running','queued','paused')"
        ).fetchone()[0]
        >= 16
    ):
        raise Problem(429, "Até 16 operações simultâneas. Conclua ou cancele uma.")


def create(db, pid, request):
    capacity(db, pid)
    if request.kind == "security" and not request.authorized:
        raise Problem(403, "Confirme autorização para avaliar os arquivos selecionados.")
    if len(set(request.document_ids)) != len(request.document_ids):
        raise Problem(422, "Selecione documentos distintos.")
    steps = plan.build(db, pid, request, config(db), models.available_local())
    op = insert(
        db,
        "operations",
        project_id=pid,
        updated_at=now(),
        goal=request.goal,
        kind=request.kind,
        criteria=request.criteria,
        authorized=request.authorized,
        document_ids=encode(request.document_ids),
        status="queued",
        steps=encode(steps),
    )
    scope = (
        "Autorização defensiva registrada" if request.kind == "security" else "Pesquisa local"
    )
    audit(
        db,
        pid,
        "Operação criada",
        f"{scope} · {op['id'][:8]} · {len(request.document_ids)} arquivo(s)",
    )
    return {
        **op,
        "steps": steps,
        "document_ids": request.document_ids,
        "error": "",
        "summary": "",
    }


def signal(db, pid, oid, action):
    project(db, pid, True)
    op = one(db, "SELECT * FROM operations WHERE id=? AND project_id=?", oid, pid)
    current = op["status"]
    options = {
        "pause": (("queued", "running"), "paused", "pausada"),
        "resume": (("paused",), "queued", "retomada"),
        "cancel": (LIVE, "cancelled", "cancelada"),
    }
    if action not in options or current not in options[action][0]:
        raise Problem(409, "Transição inválida para o estado atual.")
    if action == "resume":
        enabled(db)
    _, new, label = options[action]
    steps = json.loads(op["steps"])
    for s in steps:
        if s["status"] == "running":
            s["status"] = "pending"
    db.execute(
        "UPDATE operations SET status=?,updated_at=?,steps=?,lease=NULL,expires=NULL,next_run=0,attempts=0 WHERE id=?",
        (new, now(), encode(steps), oid),
    )
    audit(db, pid, "Operação " + label, oid[:8])


def emergency(db, value):
    if bool(one(db, "SELECT emergency FROM control")["emergency"]) == value:
        return
    db.execute("UPDATE control SET emergency=?,epoch=epoch+1", (value,))
    if value:
        for pid, oid in db.execute(
            "SELECT project_id,id FROM operations WHERE status IN ('running','queued')"
        ).fetchall():
            signal(db, pid, oid, "pause")
    audit(db, None, "Parada de emergência", "Ativada" if value else "Liberada")


def claim(path):
    with transaction(path, True) as db:
        if db.execute("SELECT emergency FROM control").fetchone()[0]:
            return
        t = time.time()
        row = db.execute(
            """SELECT * FROM operations WHERE status IN ('queued','running') AND next_run<=?
                   AND (lease IS NULL OR expires<=?) ORDER BY next_run,rowid LIMIT 1""",
            (t, t),
        ).fetchone()
        if not row:
            return
        op = dict(row)
        steps = json.loads(op["steps"])
        index = next(i for i, s in enumerate(steps) if s["status"] in ("pending", "running"))
        op.update(index=index, steps=steps, document_ids=json.loads(op["document_ids"]))
        if op["attempts"] >= 3:
            fail(db, op, "Limite de recuperações da etapa atingido.")
            return
        if op["lease"]:
            audit(db, op["project_id"], "Etapa recuperada", op["id"][:8])
        op["lease"] = uid()
        steps[index]["status"] = "running"
        steps[index]["started_at"] = now()
        steps[index]["attempt"] = steps[index].get("attempt", 0) + 1
        db.execute(
            """UPDATE operations SET lease=?,expires=?,updated_at=?,status='running',steps=?,
                   attempts=attempts+1 WHERE id=?""",
            (
                op["lease"],
                t
                + (
                    180
                    if is_synthesis(op) or plan.action(op) in ("public_answer", "intel_brief")
                    else 240
                    if plan.action(op) == "intel_collect"
                    else 90
                    if op["kind"] == "intel"
                    else 65
                    if op["kind"] == "web"
                    else LEASE_SECONDS
                ),
                now(),
                encode(steps),
                op["id"],
            ),
        )
        audit(
            db,
            op["project_id"],
            "Etapa iniciada",
            steps[index]["name"] + " · " + op["id"][:8],
        )
        return op


def active(db, op):
    return bool(
        db.execute(
            "SELECT 1 FROM operations WHERE id=? AND lease=? AND status='running' AND expires>?",
            (op["id"], op["lease"], time.time()),
        ).fetchone()
    )


def fail(db, op, message):
    op["steps"][op["index"]]["status"] = "failed"
    db.execute(
        "UPDATE operations SET status='failed',error=?,updated_at=?,lease=NULL,expires=NULL,steps=? WHERE id=?",
        (message, now(), encode(op["steps"]), op["id"]),
    )
    audit(db, op["project_id"], "Operação interrompida", op["id"][:8] + " · " + message)


def is_synthesis(op):
    return plan.action(op) in plan.MODEL_TASKS


def perform(path, op):
    i = op["index"]
    if op["kind"] == "intel":

        def stopped():
            with transaction(path) as db:
                return not active(db, op)

        return intel_engine.perform(path, op, stopped)
    if i == 0 or i == len(op["steps"]) - 1:
        return
    if op["kind"] == "security" and not op["authorized"]:
        raise Problem(403, "Autorização ausente.")

    def cancelled():
        with transaction(path) as db:
            return not active(db, op)

    if op["kind"] == "web":
        return web_service.perform(path, op, cancelled)
    if plan.action(op) == "compare":
        with transaction(path) as db:
            records = [
                one(
                    db,
                    "SELECT id,name,text FROM documents WHERE project_id=? AND id=?",
                    op["project_id"],
                    doc,
                )
                for doc in op["document_ids"]
            ]
        return parse("compare", cancelled, records=records)
    if is_synthesis(op):
        if plan.action(op) == "review" and op["steps"][i - 1]["status"] != "completed":
            return {}
        return {"inference": models.synthesize(path, op, cancelled)}
    with transaction(path) as db:
        doc = one(
            db,
            "SELECT name,text FROM documents WHERE project_id=? AND id=?",
            op["project_id"],
            op["document_ids"][i - 1],
        )
    return parse(
        "analyze",
        cancelled,
        kind=op["kind"],
        name=doc["name"],
        text=doc["text"],
        goal=op["goal"],
    )


def finish(db, op, result, delay):
    pid, oid, i = op["project_id"], op["id"], op["index"]
    done = i == len(op["steps"]) - 1
    summary = op["summary"]
    skipped = False
    if op["kind"] == "web":
        summary, skipped = web_service.finish(db, op, result)
    elif op["kind"] == "intel":
        summary, skipped = intel_engine.finish(db, op, result)
    elif i == 0:
        project(db, pid, True)
        for doc in op["document_ids"]:
            one(db, "SELECT id FROM documents WHERE id=? AND project_id=?", doc, pid)
        count = len(op["document_ids"])
        summary = f"Escopo conferido para {count} " + ("fonte." if count == 1 else "fontes.")
    elif done:
        plan.verify_coverage(db, op)
        title = (
            ("Verificação defensiva" if op["kind"] == "security" else "Análise documental")
            + " · "
            + op["goal"][:110]
        )
        knowledge.report(db, pid, title, oid)
        count = db.execute(
            "SELECT count(*) FROM evidence WHERE operation_id=? AND project_id=?",
            (oid, pid),
        ).fetchone()[0]
        partial = any(step["status"] == "failed" for step in op["steps"])
        total = len(op["document_ids"])
        summary = (
            f"{total} "
            + ("fonte processada" if total == 1 else "fontes processadas")
            + f" e {count} "
            + ("evidência." if count == 1 else "evidências.")
            + " Relatório disponível para revisão."
        )
        if partial:
            summary += " Uma ou mais etapas de IA ficaram indisponíveis."
    elif plan.action(op) == "compare":
        if not isinstance(result, list) or len(result) > 6:
            raise Problem(422, "Conferência fora dos limites.")
        for item in result:
            pair = item.pop("document_ids")
            if (
                len(pair) != 2
                or len(set(pair)) != 2
                or not set(pair) <= set(op["document_ids"])
                or item["classification"] != "inference"
            ):
                raise Problem(422, "Resultado sem duas fontes válidas do escopo.")
            knowledge.add_evidence(
                db, pid, {**item, "document_id": pair[0]}, "compare", oid, related=pair[1:]
            )
        summary = (
            f"{len(result)} possíveis divergências para revisão."
            if len(result) > 1
            else "Uma possível divergência para revisão."
            if result
            else "Nenhuma divergência identificada pelas regras disponíveis."
        )
        audit(db, pid, "Conferência de fontes", oid[:8] + " · " + summary)
    elif is_synthesis(op):
        role = "Revisão" if plan.action(op) == "review" else "Síntese"
        if "inference" in result:
            knowledge.add_evidence(db, pid, result["inference"], models.LOCAL, oid)
            summary = role + " local registrada como inferência para revisão."
        else:
            summary = role + " indisponível. Prosseguindo com os achados documentais."
            audit(db, pid, role + " omitida", summary)
    else:
        doc = op["document_ids"][i - 1]
        if (
            result["tool"] not in ("research", "headers", "dependencies")
            or plan.action(op) not in (result["tool"], "security")
            or not 1 <= len(result["findings"]) <= 12
            or len(result["relations"]) > 15
        ):
            raise Problem(422, "A ferramenta não produziu evidências válidas.")
        for finding in result["findings"]:
            knowledge.add_evidence(
                db, pid, {**finding, "document_id": doc}, result["tool"], oid
            )
        for relation in result["relations"]:
            knowledge.add_relation(db, pid, relation, doc, oid)
        summary = result["summary"][:550]
        audit(
            db,
            pid,
            "Ferramenta concluída",
            f"{result['tool']} · {oid[:8]} · {len(result['findings'])} evidência(s)",
        )
    op["steps"][i]["summary"] = summary
    op["steps"][i]["status"] = (
        "failed" if skipped or (is_synthesis(op) and "inference" not in result) else "completed"
    )
    db.execute(
        """UPDATE operations SET steps=?,updated_at=?,lease=NULL,expires=NULL,status=?,summary=?,
                  attempts=0,next_run=? WHERE id=?""",
        (
            encode(op["steps"]),
            now(),
            "completed" if done else "running",
            summary,
            time.time() + delay,
            oid,
        ),
    )
    audit(
        db,
        pid,
        "Operação concluída"
        if done
        else "Etapa omitida"
        if op["steps"][i]["status"] == "failed"
        else "Etapa concluída",
        oid[:8] + " · " + op["steps"][i]["name"],
    )


def tick(path, delay=STEP_INTERVAL):
    op = claim(path)
    if not op:
        return False
    started = time.monotonic()
    try:
        try:
            result = perform(path, op)
        except Exception:
            if not is_synthesis(op):
                raise
            result = {}
        with transaction(path, True) as db:
            if active(db, op):
                op["steps"][op["index"]]["elapsed_ms"] = round(
                    (time.monotonic() - started) * 1000
                )
                finish(db, op, result, delay)
    except Exception as exc:
        with transaction(path, True) as db:
            if active(db, op):
                fail(
                    db,
                    op,
                    exc.detail
                    if isinstance(exc, Problem)
                    else "Etapa inválida. Verifique o formato e os limites do arquivo.",
                )
    return True


def plan_rounds(path, state):
    """Agendador das missões, no máximo a cada 2 s. Falhas não derrubam o worker."""
    now_ = time.monotonic()
    if now_ - state.get("last", 0) < 2:
        return 0
    state["last"] = now_
    try:
        return intel_missions.schedule(path)
    except Exception:
        return 0


def work(path=DB):
    stop = Event()
    state = {}
    while not stop.is_set():
        if not tick(path) and not plan_rounds(path, state):
            stop.wait(0.35)


if __name__ == "__main__":
    work()
