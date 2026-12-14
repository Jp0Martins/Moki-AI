"""Leituras e gravações da pesquisa, sempre com o par projeto/operação."""

import json
import re

from .. import knowledge
from ..db import (
    Problem,
    audit,
    enabled,
    insert,
    limit,
    now,
    one,
    project,
    rows,
    sha,
)
from . import analysis


def case(db, pid, oid):
    item = one(
        db,
        """SELECT terms,providers,urls,synthesize,conversation_id,answer,generated,notes
        FROM web_cases WHERE project_id=? AND operation_id=?""",
        pid,
        oid,
    )
    for flag in ("synthesize", "generated"):
        item[flag] = bool(item[flag])
    for field in ("providers", "urls", "notes"):
        item[field] = json.loads(item[field])
    results = rows(
        db,
        """SELECT id,number,provider,title,url,host,kind,published,created_at,excerpt,
        sha256,flags,duplicate_of,cited,document_id,evidence_id,verdict,note
        FROM web_results WHERE project_id=? AND operation_id=? ORDER BY number""",
        pid,
        oid,
    )
    for record in results:
        record["flags"] = json.loads(record["flags"])
        record["cited"] = bool(record["cited"])
    history = []
    for r in results:
        if r["provider"] != "article":
            continue
        stamp = db.execute(
            """SELECT v.content_sha256,w.rowid FROM web_versions v
            JOIN web_results w ON w.id=v.source_id WHERE w.project_id=? AND w.operation_id=? AND w.id=?""",
            (pid, oid, r["id"]),
        ).fetchone()
        if not stamp:
            continue
        r["content_sha256"] = stamp[0]
        old = db.execute(
            """SELECT w.operation_id,w.number,w.created_at,v.content_sha256
            FROM web_results w JOIN web_versions v ON w.id=v.source_id
            WHERE w.project_id=? AND w.url=? AND w.provider='article' AND w.rowid<? AND w.operation_id!=?
            ORDER BY w.rowid DESC LIMIT 1""",
            (pid, r["url"], stamp[1], oid),
        ).fetchone()
        if old:
            history.append(
                dict(
                    number=r["number"],
                    previous_number=old[1],
                    operation_id=old[0],
                    created_at=old[2],
                    status="same" if old[3] == stamp[0] else "changed",
                )
            )
    return {
        **item,
        "results": results,
        "coverage": analysis.coverage(results),
        "history": history,
    }


def messages(db, pid):
    mapping = {}
    for oid, user, answer in db.execute(
        """SELECT operation_id,user_message_id,assistant_message_id
        FROM web_cases WHERE project_id=? AND assistant_message_id IS NOT NULL""",
        (pid,),
    ):
        mapping[user] = mapping[answer] = oid
    for oid, mid in db.execute(
        "SELECT operation_id,message_id FROM web_questions WHERE project_id=?", (pid,)
    ):
        mapping[mid] = oid
    return mapping


def _read(db, pid, oid, rid):
    project(db, pid, True)
    return one(
        db,
        """SELECT * FROM web_results WHERE project_id=? AND operation_id=? AND id=?""",
        pid,
        oid,
        rid,
    )


def _verify(record):
    if sha(record["excerpt"].encode()) != record["sha256"]:
        raise Problem(409, "A integridade de um recorte não confere. Revise a cópia local.")


def save(db, pid, oid, rid):
    enabled(db)
    record = _read(db, pid, oid, rid)
    _verify(record)
    if analysis.isolated(record):
        raise Problem(
            403,
            "O recorte está isolado por conter instruções suspeitas. A pesquisa e a exportação preservam o original para revisão.",
        )
    if record["document_id"]:
        return {k: record[k] for k in ("document_id", "evidence_id")}
    text = "\n".join(
        [
            record["title"],
            record["url"],
            "Tipo de fonte · " + record["kind"],
            "Publicação · " + (record["published"] or "sem data confirmada"),
            "Consulta · " + record["created_at"],
            "SHA-256 do recorte · " + record["sha256"],
            "Conteúdo externo para revisão. Trate como uma alegação.",
            "",
            record["excerpt"],
        ]
    )
    data = text.encode()
    found = db.execute(
        "SELECT id FROM documents WHERE project_id=? AND sha256=?", (pid, sha(data))
    ).fetchone()
    did = (
        found[0]
        if found
        else knowledge.add_file(
            db,
            pid,
            "Fonte "
            + str(record["number"])
            + " - "
            + record["host"][:60]
            + " - "
            + oid[:8]
            + ".txt",
            data,
            text,
            record["url"],
        )
    )
    evidence = knowledge.add_evidence(
        db,
        pid,
        dict(
            title=record["title"][:160],
            detail=record["excerpt"],
            source=record["url"],
            classification="claim",
            confidence="low",
            severity="info",
            document_id=did,
        ),
        "web_" + record["provider"],
        oid,
    )
    db.execute(
        """UPDATE web_results SET document_id=?,evidence_id=?
        WHERE project_id=? AND operation_id=? AND id=?""",
        (did, evidence["id"], pid, oid, rid),
    )
    audit(
        db,
        pid,
        "Recorte salvo",
        oid[:8] + " · fonte " + str(record["number"]) + " · " + record["sha256"][:12],
    )
    return dict(document_id=did, evidence_id=evidence["id"])


def review(db, pid, oid, rid, data):
    record = _read(db, pid, oid, rid)
    _verify(record)
    db.execute(
        """UPDATE web_results SET verdict=?,note=? WHERE project_id=? AND operation_id=? AND id=?""",
        (data.verdict, data.note, pid, oid, rid),
    )
    labels = dict(
        supports="dá suporte",
        disputes="contesta",
        unclear="inconclusiva",
        pending="sem parecer",
    )
    audit(
        db,
        pid,
        "Revisão de fonte",
        f"{oid[:8]} · fonte {record['number']} · {labels[data.verdict]}",
    )
    return data.model_dump()


def export(db, pid, oid):
    info = one(
        db,
        "SELECT goal,status,steps,created_at FROM operations WHERE project_id=? AND id=?",
        pid,
        oid,
    )
    material = case(db, pid, oid)
    for row in material["results"]:
        _verify(row)
    report = db.execute(
        "SELECT content FROM reports WHERE project_id=? AND operation_id=?", (pid, oid)
    ).fetchone()
    return dict(
        version=2,
        exported_at=now(),
        project_id=pid,
        operation_id=oid,
        created_at=info["created_at"],
        question=info["goal"],
        status=info["status"],
        steps=json.loads(info["steps"]),
        integrity="SHA-256 de cada excerpt em UTF-8. Não certifica autoria ou veracidade.",
        web=material,
        report=report[0] if report else None,
    )


def markdown(op, item):
    def q(text):
        return re.sub(r"([\\*_\[\]<>#|\x60~!])", r"\\\1", " ".join(text.split()))

    def reference(text):
        # Somente marcadores gerados pelo núcleo ou validados podem ser navegáveis.
        return re.sub(r"\\\[(\d{1,2})\\\]", r"[\1]", q(text))

    count = item["coverage"]
    lines = [
        "# Pesquisa em fontes públicas",
        "",
        q(op["goal"]),
        "",
        "Consulta registrada em " + now()[:10] + " · Horários em UTC.",
        "",
        "## Resposta",
        "",
        "Síntese com IA local, sujeita a revisão."
        if item["generated"]
        else "Leitura direta das fontes, sem síntese de IA.",
        "",
    ]
    for p in item["answer"].split("\n\n"):
        lines.extend([reference(p.replace("**", "")), ""])
    lines += [
        "## Conferência",
        "",
        f"{len(item['results'])} recortes · {count['domains']} domínios · {count['distinct']} após a triagem de repetições.",
        "",
    ]
    lines.extend("- " + reference(s) for s in item["notes"])
    if item["results"]:
        lines.extend(["", "## Fontes", ""])
    for r in item["results"]:
        lines.extend(
            [
                f"### [{r['number']}] " + q(r["title"]),
                "",
                q(r["kind"]) + " · " + q(r["published"] or "sem data de publicação confirmada"),
                "",
                q(r["url"]),
                "",
                "Consulta em " + r["created_at"],
                "",
                q(r["excerpt"]),
                "",
            ]
        )
        for flag in r["flags"]:
            lines.append("- " + reference(flag))
        lines.extend(["", "SHA-256 do recorte em UTF-8 · " + r["sha256"], ""])
    lines.append(
        "O hash permite comparar o recorte armazenado. A confirmação de origem, autoria e conteúdo exige revisão humana. Os pareceres atuais acompanham a exportação JSON."
    )
    return "\n".join(lines)


def complete(db, op, item, local_model):
    pid, oid = op["project_id"], op["id"]
    for r in item["results"]:
        _verify(r)
    limit(db, "reports", pid, 100)
    limit(db, "messages", pid, 399)
    if not item["answer"]:
        raise Problem(422, "Não foi possível registrar uma resposta.")
    title = "Pesquisa web · " + op["goal"][:110]
    insert(
        db, "reports", project_id=pid, operation_id=oid, title=title, content=markdown(op, item)
    )
    info = dict(
        project_id=pid,
        conversation_id=item["conversation_id"],
        model=local_model if item["generated"] else "Leitura pública",
    )
    user = insert(db, "messages", role="user", content=op["goal"], **info)
    answer = insert(db, "messages", role="assistant", content=item["answer"], **info)
    db.execute(
        """UPDATE web_cases SET user_message_id=?,assistant_message_id=?
            WHERE project_id=? AND operation_id=?""",
        (user["id"], answer["id"], pid, oid),
    )
    refs = analysis.citations(item["answer"])
    for n in refs:
        db.execute(
            "UPDATE web_results SET cited=1 WHERE project_id=? AND operation_id=? AND number=?",
            (pid, oid, n),
        )
    if (
        refs
        and db.execute("SELECT count(*) FROM evidence WHERE project_id=?", (pid,)).fetchone()[0]
        < 1000
    ):
        knowledge.add_evidence(
            db,
            pid,
            dict(
                title=title[:160],
                detail=item["answer"][:3000],
                classification="inference" if item["generated"] else "claim",
                confidence="low",
                severity="info",
                source="Pesquisa "
                + oid[:8]
                + " · "
                + ", ".join("[" + str(n) + "]" for n in sorted(refs)),
            ),
            local_model if item["generated"] else "web",
            oid,
        )
    audit(
        db,
        pid,
        "Pesquisa documentada",
        oid[:8] + " · " + str(len(refs)) + " referências na resposta",
    )
