"""Planejamento local de trabalho finito. Nenhum valor de documento vira ação."""

from .db import Problem, one

MODEL_TASKS = {"synthesis", "review"}
SWITCHES = {"research", "compare", "headers", "dependencies"}


def action(op):
    """Operações anteriores ao plano tipado continuam retomáveis."""
    i = op["index"]
    step = op["steps"][i]
    if "action" in step:
        return step["action"]
    if i == 0:
        return "scope"
    if i == len(op["steps"]) - 1:
        return "report"
    if i > len(op["document_ids"]):
        return "synthesis"
    return "research" if op["kind"] == "research" else "security"


def build(db, pid, request, switches, local):
    steps = []

    def include(key, name):
        steps.append(dict(action=key, name=name, status="pending"))

    include("scope", "Conferir escopo e planejar análise")
    research = request.kind == "research"
    if request.review and not request.synthesize:
        raise Problem(422, "A revisão crítica precisa de uma síntese local.")
    for doc in request.document_ids:
        name = one(db, "SELECT name FROM documents WHERE project_id=? AND id=?", pid, doc)[
            "name"
        ]
        key = (
            "research"
            if research
            else {"headers.json": "headers", "package.json": "dependencies"}.get(name.lower())
        )
        if not key:
            raise Problem(422, "Use apenas headers.json ou package.json autorizados.")
        if not switches.get(key, True):
            raise Problem(403, "Ferramenta desativada. Revise as configurações de ferramentas.")
        include(key, ("Analisar " if research else "Verificar controles em ") + name)
    if research and len(request.document_ids) > 1 and switches.get("compare", True):
        include("compare", "Conferir divergências entre as fontes")
    if request.synthesize:
        if not research or not local:
            raise Problem(
                422, "Síntese disponível somente para pesquisas com IA local instalada."
            )
        include("synthesis", "Avaliar achados com IA local")
    if request.review:
        include("review", "Revisar a síntese e apontar lacunas")
    include("report", "Conferir cobertura e emitir relatório")
    return steps


def verify_coverage(db, op):
    """A conclusão técnica depende de achados de cada fonte autorizada."""
    recorded = {
        row[0]
        for row in db.execute(
            """SELECT DISTINCT document_id FROM evidence WHERE project_id=? AND operation_id=?
        AND tool IN ('research','headers','dependencies')""",
            (op["project_id"], op["id"]),
        )
    }
    if recorded != set(op["document_ids"]):
        raise Problem(409, "Há fontes sem evidências ou fora da seleção. Revise a operação.")
