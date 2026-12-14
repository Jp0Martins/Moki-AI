"""Execução por etapas. A IA não escolhe destinos, não aciona rede e não escolhe permissões."""

from __future__ import annotations

import os
import time
from urllib.parse import urlsplit

from .. import geography, literature, models, open_sources, references
from ..db import Problem, audit, enabled, encode, insert, project, transaction
from ..public_http import PublicError, article_url
from . import analysis, feeds, planner, store

NETWORK = {"public_search", "public_read"}
MAX_PER_HOUR = 60


def _assert_scope(op, item):
    if not op["authorized"] or op["document_ids"] or op["kind"] != "web":
        raise Problem(403, "Autorização de pesquisa inválida.")
    stamp = planner.scope_digest(
        op["project_id"], op["id"], item["conversation_id"], op["goal"], item
    )
    if op["steps"][0].get("scope_sha256") != stamp:
        raise Problem(409, "O escopo salvo diverge da autorização. Gere uma nova pesquisa.")
    expected = planner.steps(item)
    actual = op["steps"]
    fields = ("action", "provider", "position")
    if len(expected) != len(actual) or any(
        a.get(k) != b.get(k) for a, b in zip(expected, actual) for k in fields
    ):
        raise Problem(409, "As etapas divergem da pesquisa aprovada.")


def _check_lease(db, op):
    enabled(db)
    project(db, op["project_id"], True)
    if not db.execute(
        """SELECT 1 FROM operations WHERE project_id=? AND id=?
                AND lease=? AND status='running' AND expires>? AND authorized=1""",
        (op["project_id"], op["id"], op["lease"], time.time()),
    ).fetchone():
        raise Problem(409, "Pesquisa interrompida.")


def _before_send(path, op, key, bucket, cancelled):
    # A intenção e a reserva são confirmadas antes do GET. Um crash entre o GET
    # e o commit não implica permissão para repetir a consulta automaticamente.
    delay = 7 if key == "gdelt" else 5
    deadline = time.monotonic() + 8
    while True:
        with transaction(path, True) as db:
            _check_lease(db, op)
            if not planner.is_on(db, key):
                raise Problem(403, "Fonte desativada.")
            if db.execute(
                "SELECT 1 FROM web_access WHERE operation_id=? AND step=?",
                (op["id"], op["index"]),
            ).fetchone():
                raise PublicError(
                    "Leitura interrompida após reserva. Para evitar reenvio, repita somente com nova autorização."
                )
            now = time.time()
            if (
                db.execute(
                    "SELECT count(*) FROM web_access WHERE started>=?", (now - 3600,)
                ).fetchone()[0]
                >= MAX_PER_HOUR
            ):
                raise PublicError(
                    "Limite de 60 consultas por hora atingido. Tente em outro momento."
                )
            previous = db.execute(
                "SELECT max(started) FROM web_access WHERE bucket=?", (bucket,)
            ).fetchone()[0]
            remaining = (previous or 0) + delay - now
            if remaining <= 0:
                db.execute(
                    "INSERT INTO web_access VALUES (?,?,?,?,?,?)",
                    (op["project_id"], op["id"], op["index"], key, bucket, now),
                )
                audit(
                    db,
                    op["project_id"],
                    "Leitura pública reservada",
                    op["id"][:8] + " · " + planner.ALL[key]["name"],
                )
                return
        if time.monotonic() + remaining > deadline or cancelled():
            raise PublicError("Intervalo mínimo da fonte. Tente em outro momento.")
        time.sleep(min(remaining, 0.2))


def _fetch(path, op, item, step, cancelled):
    if os.environ.get("MOKI_BLOCK_PUBLIC") == "1":
        raise PublicError("Pesquisa sem rede nesta base de teste.")
    key = step["provider"]
    terms = item["terms"]
    if key == "article":
        url = item["urls"][step["position"]]
        if article_url(url) != url:
            raise PublicError("O endereço não confere com a autorização.")
        bucket = "article:" + urlsplit(url).hostname
    else:
        terms = open_sources.validate_terms(terms)
        bucket = "ibge" if key == "sidra" else key
    _before_send(path, op, key, bucket, cancelled)
    if cancelled():
        raise Problem(409, "Pesquisa interrompida.")
    if key == "article":
        hits = feeds.article(url, cancelled)
    elif key in geography.PROVIDERS:
        hits = geography.search(key, terms, cancelled=cancelled)
    elif key in references.PROVIDERS:
        hits = references.search(key, terms, cancelled=cancelled)
    elif key in literature.PROVIDERS:
        hits = literature.search(key, terms, cancelled=cancelled)
    elif key in feeds.SOURCES:
        hits = feeds.fetch(key, terms, cancelled)
    else:
        hits = open_sources.search(key, terms, cancelled=cancelled)
    return analysis.clean(key, hits, op["goal"] if key == "article" else terms)


def perform(path, op, cancelled):
    step = op["steps"][op["index"]]
    action = step["action"]
    with transaction(path) as db:
        _check_lease(db, op)
        item = store.case(db, op["project_id"], op["id"])
        _assert_scope(op, item)
    if action in NETWORK:
        try:
            return {"records": _fetch(path, op, item, step, cancelled)}
        except PublicError as exc:
            return {"issue": str(exc)}
        except (Problem, TypeError, ValueError, KeyError, IndexError, AttributeError):
            return {
                "issue": "A fonte não forneceu um recorte que possa ser processado com segurança."
            }
    records = item["results"]
    for r in records:
        store._verify(r)
    if action == "public_assess":
        notes = analysis.assess(records, op["goal"])
        for version in item["history"]:
            label = "mudou" if version["status"] == "changed" else "permaneceu igual"
            notes.append(
                f"O texto extraído da fonte [{version['number']}] {label} em relação à leitura de {version['created_at'][:10]}. A pergunta pode mudar o recorte."
            )
        selected = analysis.select(records, op["goal"], item["terms"])
        return {
            "records": records,
            "notes": notes,
            "answer": analysis.digest(selected, len(records)),
        }
    if action == "public_answer":
        selected = analysis.select(records, op["goal"], item["terms"])
        if not selected:
            return {"issue": "Síntese omitida por falta de recortes utilizáveis."}
        selected = analysis.synthesis_sources(selected, op["goal"], models.CONTAINER)
        system, user = analysis.prompt(op["goal"], selected, models.CONTAINER)
        try:
            answer = models.web_answer(path, op, system, user, cancelled)
            answer = analysis.compose(answer, selected)
            if answer:
                return {"answer": answer}
            return {
                "issue": "As citações ou os valores da síntese não passaram na conferência. Mantive a leitura direta."
            }
        except Exception:
            return {
                "issue": "A IA local não concluiu a síntese. Mantive a leitura direta com referências."
            }
    raise Problem(409, "Etapa de pesquisa desconhecida.")


def finish(db, op, result):
    pid, oid = op["project_id"], op["id"]
    item = store.case(db, pid, oid)
    _check_lease(db, op)
    _assert_scope(op, item)
    step = op["steps"][op["index"]]
    action = step["action"]
    notes = item["notes"]
    issue = (result or {}).get("issue")
    if issue:
        summary = issue
        if action in NETWORK:
            issue = step["name"] + " · " + issue
        notes.append(issue)
    elif action == "scope":
        summary = "Plano conferido. Somente os termos e endereços aprovados serão consultados."
    elif action in NETWORK:
        records = result["records"]
        for number, record in enumerate(records, len(item["results"]) + 1):
            fields = {**record, "flags": encode(record["flags"])}
            digest = fields.pop("content_sha256", None)
            row = insert(
                db, "web_results", project_id=pid, operation_id=oid, number=number, **fields
            )
            if digest:
                db.execute("INSERT INTO web_versions VALUES(?,?)", (row["id"], digest))
        summary = (
            "1 recorte registrado."
            if len(records) == 1
            else (
                f"{len(records)} recortes registrados."
                if records
                else "Nenhum recorte pertinente encontrado."
            )
        )
        if not records:
            notes.append(step["name"] + " · " + summary)
    elif action == "public_assess":
        for record in result["records"]:
            db.execute(
                """UPDATE web_results SET duplicate_of=?,flags=? WHERE project_id=? AND operation_id=? AND id=?""",
                (record["duplicate_of"], encode(record["flags"]), pid, oid, record["id"]),
            )
        notes.extend(result["notes"])
        db.execute(
            "UPDATE web_cases SET answer=? WHERE project_id=? AND operation_id=?",
            (result["answer"], pid, oid),
        )
        summary = "Procedência, semelhanças e limitações verificadas."
    elif action == "public_answer":
        db.execute(
            "UPDATE web_cases SET answer=?,generated=1 WHERE project_id=? AND operation_id=?",
            (result["answer"], pid, oid),
        )
        summary = "Síntese local com referências conferidas. Confira o conteúdo de cada trecho."
    elif action == "report":
        store.complete(db, op, item, models.LOCAL)
        count = len(item["results"])
        summary = (
            "Uma fonte registrada."
            if count == 1
            else (f"{count} fontes registradas." if count else "Sem recortes utilizáveis.")
        )
        if any(s["status"] == "failed" for s in op["steps"]):
            summary += " Veja as limitações no relatório."
        elif count:
            summary += " Resposta e relatório disponíveis."
    else:
        raise Problem(409, "Etapa de pesquisa inválida.")
    db.execute(
        "UPDATE web_cases SET notes=? WHERE project_id=? AND operation_id=?",
        (encode(notes), pid, oid),
    )
    return summary, bool(issue)
