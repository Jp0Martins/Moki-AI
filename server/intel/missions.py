"""Missões de inteligência: prévia local, autorização selada, agendamento durável e sinais.

A prévia não abre conexões. A autorização sela o plano exibido (fontes, termos, domínios,
cadência, rodadas, prazo e teto de consultas). Cada rodada confere o SHA-256 do escopo antes
de consultar qualquer fonte. O agendador roda no worker e sobrevive a reinícios.
"""

from __future__ import annotations

import hmac
import json
import re
import secrets
import time
import unicodedata
from datetime import UTC, datetime, timedelta

from .. import models
from ..capabilities.research import _fold
from ..db import Problem, audit, enabled, encode, insert, now, one, project, rows, sha, transaction, uid
from ..discovery import planner as web_planner
from ..open_sources import validate_terms
from ..public_http import PublicError, asset_host, feed_url
from . import sources

TTL = 900
MAX_PER_HOUR = 240
_KEY = secrets.token_bytes(32)
_TYPES = {
    sources.ORG: "Organização",
    sources.EVENT: "Evento ou tema",
    sources.TECH: "Tecnologia ou produto",
    sources.OWN: "Ativo próprio",
}
DEFAULTS = {
    sources.ORG: ["wikidata", "wikipedia", "rdap", "wayback", "kev", "nvd", "epss", "gdelt_doc", "hackernews", "openalex", "feed"],
    sources.EVENT: ["wikidata", "wikipedia", "gdelt_doc", "gdelt", "hackernews", "openalex", "arquivo", "feed"],
    sources.TECH: ["wikidata", "wikipedia", "kev", "nvd", "epss", "gdelt_doc", "hackernews", "openalex", "feed"],
    sources.OWN: ["rdap", "wayback", "dns", "ct", "headers", "gdelt_doc", "hackernews", "feed"],
}
ORDER = ["wikidata", "wikipedia", "rdap", "wayback", "dns", "ct", "headers", "kev", "nvd", "epss",
         "gdelt_doc", "gdelt", "hackernews", "feed", "openalex", "crossref", "europepmc", "camara",
         "ibge", "bcb", "ipea", "arquivo"]
_DENY = re.compile(
    r"\b(?:cpf|rg|celular|whatsapp|telegram|telefone|e-?mail pessoal|senhas?|passwords?|dados pessoais|"
    r"endereco residencial|onde mora|onde vive|rastre\w+|stalk\w*|dossie|dox\w*|localizar pessoas?|"
    r"perfil pessoal|perfis sociais|quem (?:e|foi|sao|seria)|who (?:is|was|are)|historico pessoal|"
    r"dados de contato|identidade real|geolocaliz\w*|placa de veiculo|home address|phone number|"
    r"track (?:a |this )?person|instagram|linkedin|facebook|tiktok|credenciais vazadas|leaked credentials|"
    r"invadir|invasao de|obter acesso|contornar|burlar|bypass|brute ?force|forca bruta|ddos|"
    r"phishing contra|escanear|varredura|nmap|shodan|masscan|enumerar|exploit(?:ar|e|ing)?)\b"
    r"|\b(?:sr|sra|dr|dra|mr|mrs|ms)\.?\s+[a-z]"
)
_SCOPE = ("Use um alvo público e impessoal: organização, evento, tecnologia ou ativo próprio verificado. "
          "Pessoas, dados de contato e ações ofensivas ficam fora do escopo.")


def _plain(value):
    return unicodedata.normalize("NFC", " ".join(value.split()))


def _clean(value):
    value = _plain(value)
    if _DENY.search(_fold(value)) or not any(c.isalpha() for c in value):
        raise Problem(422, _SCOPE)
    return value


def terms_of(target):
    """Termo transmitido às fontes: letras, números, espaço e hífen."""
    query = " ".join(re.sub(r"[^\wÀ-ÿ -]+", " ", target).replace("_", " ").split())[:100]
    try:
        return validate_terms(query)
    except PublicError:
        raise Problem(422, "Use o nome público do alvo, sem operadores, siglas técnicas ou dados de contato.") from None


def is_on(db, key):
    if key in sources.SOURCES:
        row = db.execute("SELECT enabled FROM switches WHERE id=?", ("intel_" + key,)).fetchone()
        return not row or bool(row[0])
    return web_planner.is_on(db, key)


def catalog(settings):
    out = []
    for key, item in sources.SOURCES.items():
        out.append(dict(id=key, name=item["name"], purpose=item["purpose"], license=item["license"],
                        url=item["url"], limitations=item["limitations"], language=item["language"],
                        grade=item["grade"], types=list(item["types"]), own=item["own"],
                        enabled=settings.get("intel_" + key, True)))
    for key, (grade, _, types) in sources.LEGACY.items():
        meta = web_planner.PROVIDERS[key]
        out.append(dict(id=key, name=meta["name"], purpose=meta["purpose"], license=meta["license"],
                        url=meta["url"], limitations=meta["limitations"], language=meta["language"],
                        grade=grade, types=list(types), own=False,
                        enabled=settings.get("web_" + key, True)))
    return out


def tools(settings):
    return [
        dict(id="intel_" + key, name=item["name"], purpose=item["purpose"], license=item["license"],
             url=item["url"], limitations=item["limitations"], category="B" if not item["own"] else "A",
             status="available", enabled=settings.get("intel_" + key, True))
        for key, item in sources.SOURCES.items()
    ]


def switch(db, key, value):
    source = key.removeprefix("intel_")
    if source not in sources.SOURCES:
        raise Problem(403, "Fonte fora da lista configurável.")
    if not value:
        for plan, in db.execute("SELECT plan FROM intel_missions WHERE status='active'"):
            if source in json.loads(plan)["sources"]:
                raise Problem(409, "Pause ou encerre as missões que usam esta fonte antes de desativá-la.")
    db.execute(
        "INSERT INTO switches VALUES(?,?) ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
        (key, value),
    )
    audit(db, None, "Fonte de inteligência configurada",
          sources.SOURCES[source]["name"] + (" ativa" if value else " desativada"))


def verified(db):
    return {r[0] for r in db.execute("SELECT domain FROM intel_assets WHERE verified_at IS NOT NULL")}


def tasks(plan):
    out = []

    def add(provider, label, **params):
        out.append(dict(provider=provider, label=label, params=params))

    for key in sorted(plan["sources"], key=ORDER.index):
        terms = plan["terms"]
        if key == "wikidata":
            add(key, plan["qid"] or terms, terms=terms, qid=plan["qid"] or "")
        elif key == "wikipedia":
            add(key, terms + " · inglês", terms=terms, lang="en")
            add(key, terms + " · português", terms=terms, lang="pt")
        elif key in ("rdap", "wayback", "dns", "ct", "headers"):
            for domain in plan["domains"]:
                if key == "rdap" and domain.rsplit(".", 1)[-1] not in sources.RDAP:
                    continue
                add(key, domain, domain=domain)
        elif key == "kev":
            add(key, terms, terms=terms, aliases=plan["aliases"], products=plan["products"])
        elif key == "nvd":
            for term in list(dict.fromkeys([terms, *plan["products"]]))[:3]:
                add(key, term, terms=term)
        elif key == "epss":
            add(key, "CVEs coletados na rodada", cves=plan["cves"])
        elif key == "feed":
            for url in plan["feeds"]:
                add(key, url.split("/")[2], url=url)
        else:
            add(key, terms, terms=terms)
    return out


def estimate(task_list):
    total = 0
    for task in task_list:
        total += sources.SOURCES[task["provider"]]["requests"] if task["provider"] in sources.SOURCES else 1
    return total


def check(db, request):
    kind = request.target_type
    target = _clean(request.target)
    objective = _clean(request.objective)
    pid = request.project_id
    if pid:
        project(db, pid, True)
    own = verified(db)
    try:
        domains = list(dict.fromkeys(sources.registrable(asset_host(d)) for d in request.domains))
        feeds = [feed_url(u) for u in request.feeds]
    except PublicError as exc:
        raise Problem(422, str(exc)) from None
    if any(len(u) > 500 for u in feeds):
        raise Problem(422, "Use endereços de feed de até 500 caracteres.")
    if kind == sources.OWN:
        try:
            primary = sources.registrable(asset_host(target))
        except PublicError:
            raise Problem(422, "Para ativo próprio, informe o domínio verificado como alvo.") from None
        domains = list(dict.fromkeys([primary, *domains]))
        missing = [d for d in domains if d not in own]
        if missing:
            raise Problem(403, "Comprove o controle por registro TXT antes de avaliar: " + ", ".join(missing) + ".")
        target = primary
        terms = terms_of(primary.split(".")[0])
    else:
        terms = terms_of(target)
    aliases = [_clean(a) for a in request.aliases]
    products = []
    for product in request.products:
        products.append(terms_of(_clean(product)))
    requirements = [_clean(r) for r in request.requirements]
    hypotheses = [_clean(h) for h in request.hypotheses]
    if len(hypotheses) == 1:
        raise Problem(422, "A matriz ACH precisa de pelo menos duas hipóteses concorrentes.")
    allowed = [k for k in ORDER if (k in sources.SOURCES and kind in sources.SOURCES[k]["types"])
               or (k in sources.LEGACY and kind in sources.LEGACY[k][2])]
    chosen = request.sources
    if chosen is None:
        chosen = [k for k in DEFAULTS[kind] if is_on(db, k)]
    if len(set(chosen)) != len(chosen) or any(k not in allowed for k in chosen):
        raise Problem(422, "Escolha fontes compatíveis com o tipo de alvo.")
    if any(not is_on(db, k) for k in chosen):
        raise Problem(403, "Uma fonte está desativada. Revise Ferramentas.")
    if "feed" in chosen and not feeds:
        chosen = [k for k in chosen if k != "feed"]
    if feeds and "feed" not in chosen:
        raise Problem(422, "Inclua a fonte de feeds para usar os endereços informados.")
    if not domains:
        chosen = [k for k in chosen if k not in ("rdap", "wayback", "dns", "ct", "headers")]
    if "epss" in chosen and not ({"kev", "nvd"} & set(chosen) or request.cves):
        raise Problem(422, "O EPSS depende de CVEs do KEV, da NVD ou informados na missão.")
    if not chosen:
        raise Problem(422, "Selecione ao menos uma fonte aplicável.")
    local = models.available_local()
    synthesize = local if request.synthesize is None else request.synthesize
    if synthesize and not local:
        raise Problem(409, "A IA local está indisponível. Desative a síntese.")
    plan = dict(
        target=target, target_type=kind, objective=objective, project_id=pid, terms=terms,
        qid=request.qid or "", aliases=aliases, domains=domains, products=products,
        cves=list(request.cves), feeds=feeds, requirements=requirements, hypotheses=hypotheses,
        sources=sorted(chosen, key=ORDER.index), cadence=request.cadence_hours * 3600,
        max_rounds=request.max_rounds if request.cadence_hours else 1,
        deadline_days=request.deadline_days, stop_when_answered=request.stop_when_answered,
        synthesize=bool(synthesize), verified=sorted(d for d in domains if d in own),
    )
    plan["tasks"] = tasks(plan)
    plan["per_round"] = estimate(plan["tasks"])
    plan["max_requests"] = min(5000, plan["per_round"] * plan["max_rounds"])
    if plan["per_round"] > 120:
        raise Problem(422, "O plano excede 120 consultas por rodada. Reduza fontes, domínios ou feeds.")
    return plan


def _sign(plan, epoch, nonce):
    return hmac.digest(_KEY, encode([plan, epoch, nonce]).encode(), "sha256").hex()


def _request_fields(request):
    return request.model_dump(exclude={"approved", "fingerprint"})


def preview(db, request):
    epoch = enabled(db)
    plan = check(db, request)
    nonce = str(int(time.time()) + TTL) + "." + secrets.token_hex(16)
    warnings = [
        "Pessoas não são alvo. Se o Wikidata identificar o alvo como pessoa, a missão é bloqueada.",
        f"Até {plan['per_round']} consultas públicas por rodada e {plan['max_requests']} no total, com intervalos por fonte.",
    ]
    if plan["cadence"]:
        warnings.append(
            f"Monitoramento: até {plan['max_rounds']} rodadas a cada {plan['cadence'] // 3600} h, por no máximo {plan['deadline_days']} dias."
        )
    if "epss" in plan["sources"]:
        warnings.append("O EPSS recebe somente identificadores CVE validados, coletados na própria rodada.")
    if "gdelt_doc" in plan["sources"] or "gdelt" in plan["sources"]:
        warnings.append("O GDELT limita a frequência. Uma falha é repetida na rodada seguinte.")
    if plan["target_type"] == sources.OWN:
        warnings.append("DNS, certificados e cabeçalhos só são consultados para domínios com controle comprovado.")
    if plan["feeds"]:
        warnings.append("Os feeds são lidos com robots.txt, sem seguir links nem redirecionamentos.")
    fields = _request_fields(request)
    fields.update(sources=plan["sources"], synthesize=plan["synthesize"])
    return dict(
        plan=plan,
        request=fields,
        type_label=_TYPES[plan["target_type"]],
        steps=[dict(provider=t["provider"], label=t["label"],
                    name=(sources.SOURCES.get(t["provider"]) or web_planner.PROVIDERS[t["provider"]])["name"])
               for t in plan["tasks"]],
        warnings=warnings,
        fingerprint=nonce + "." + _sign(fields, epoch, nonce),
    )


def scope_digest(pid, mid, plan):
    return sha(encode([pid, mid, plan]).encode())


def start(db, request, new_project):
    if not request.approved:
        raise Problem(403, "Confira e autorize o plano da missão.")
    epoch = enabled(db)
    nonce, signature = request.fingerprint.rsplit(".", 1)
    fields = _request_fields(request)
    if (
        not hmac.compare_digest(signature, _sign(fields, epoch, nonce))
        or int(nonce.split(".")[0]) <= time.time()
        or db.execute("SELECT 1 FROM intel_missions WHERE fingerprint=?", (request.fingerprint,)).fetchone()
    ):
        raise Problem(409, "Prévia alterada, expirada ou já utilizada.")
    plan = check(db, request)
    if plan["sources"] != fields["sources"] or plan["synthesize"] != fields["synthesize"]:
        raise Problem(409, "O plano mudou. Gere uma nova prévia.")
    from .. import contracts as c

    pid = plan["project_id"]
    if not pid:
        pid = new_project(db, c.Project(
            name=("Inteligência · " + plan["target"])[:80],
            goal=plan["objective"][:1000],
            instructions="Missão de inteligência em fontes públicas. Diferencie fato, alegação e inferência. Pessoas não são alvo.",
        ))["id"]
    if db.execute("SELECT count(*) FROM intel_missions WHERE status IN ('active','paused')").fetchone()[0] >= 12:
        raise Problem(429, "Até 12 missões ativas ou pausadas. Encerre uma missão antes de iniciar outra.")
    mid = uid()
    deadline = (datetime.now(UTC) + timedelta(days=plan["deadline_days"])).isoformat(timespec="seconds")
    insert(
        db, "intel_missions", id=mid, project_id=pid, updated_at=now(),
        title=f"{_TYPES[plan['target_type']]} · {plan['target']}"[:120], target=plan["target"],
        target_type=plan["target_type"], objective=plan["objective"], plan=encode(plan),
        fingerprint=request.fingerprint, scope_sha256=scope_digest(pid, mid, plan), status="active",
        max_rounds=plan["max_rounds"], cadence=plan["cadence"], deadline=deadline,
        max_requests=plan["max_requests"], next_round=time.time(),
    )
    audit(db, pid, "Missão de inteligência autorizada",
          f"{mid[:8]} · {plan['target']} · {len(plan['tasks'])} consultas planejadas por rodada")
    return dict(project_id=pid, mission_id=mid)


def load(db, pid, mid):
    mission = one(db, "SELECT * FROM intel_missions WHERE project_id=? AND id=?", pid, mid)
    mission["plan"] = json.loads(mission["plan"])
    return mission


def round_steps(mission, number):
    plan = mission["plan"]
    steps = [dict(action="intel_scope", name=f"Conferir a autorização da rodada {number}", status="pending",
                  round=number, scope_sha256=mission["scope_sha256"])]
    for index, task in enumerate(plan["tasks"]):
        meta = sources.SOURCES.get(task["provider"]) or web_planner.PROVIDERS[task["provider"]]
        steps.append(dict(action="intel_collect", name=f"Coletar · {meta['name']} · {task['label']}"[:160],
                          status="pending", provider=task["provider"], position=index))
    steps.append(dict(action="intel_analyze", name="Graduar fontes, cruzar fatos e avaliar requisitos", status="pending"))
    if plan["synthesize"]:
        steps.append(dict(action="intel_brief", name="Redigir síntese com IA local e conferir citações", status="pending"))
    steps.append(dict(action="intel_report", name="Emitir o produto de inteligência da rodada", status="pending"))
    return steps


def _live(db, oid):
    if not oid:
        return False
    row = db.execute("SELECT status FROM operations WHERE id=?", (oid,)).fetchone()
    return bool(row and row[0] in ("queued", "running", "paused"))


def _close(db, mission, status, reason):
    db.execute(
        "UPDATE intel_missions SET status=?,stop_reason=?,next_round=NULL,updated_at=? WHERE id=?",
        (status, reason, now(), mission["id"]),
    )
    audit(db, mission["project_id"], "Missão encerrada" if status == "completed" else "Missão interrompida",
          f"{mission['id'][:8]} · {reason}")


def _expired(mission):
    try:
        return datetime.fromisoformat(mission["deadline"]) <= datetime.now(UTC)
    except ValueError:
        return True


def schedule(path, clock=None):
    """Cria rodadas vencidas. Chamado pelo worker quando a fila está ociosa."""
    t = clock or time.time()
    created = 0
    with transaction(path, True) as db:
        if db.execute("SELECT emergency FROM control").fetchone()[0]:
            return 0
        for mission in rows(db, """SELECT * FROM intel_missions WHERE status='active'
                AND (next_round IS NULL OR next_round<=?) ORDER BY next_round LIMIT 6""", t):
            if _live(db, mission["last_operation_id"]):
                continue
            if mission["next_round"] is None:
                # A rodada anterior terminou sem relatório: falha ou cancelamento manual.
                last = db.execute("SELECT status FROM operations WHERE id=?", (mission["last_operation_id"],)).fetchone()
                if last and last[0] == "completed":
                    continue
                failures = mission["failures"] + 1
                if failures >= 3:
                    _close(db, mission, "failed", "Três rodadas seguidas sem concluir.")
                    continue
                retry = t + (900 if not mission["cadence"] else min(mission["cadence"], 3600))
                db.execute("UPDATE intel_missions SET failures=?,next_round=?,updated_at=? WHERE id=?",
                           (failures, retry, now(), mission["id"]))
                audit(db, mission["project_id"], "Rodada sem conclusão",
                      f"{mission['id'][:8]} · nova tentativa agendada")
                continue
            if _expired(mission):
                _close(db, mission, "completed", "Prazo da missão encerrado.")
                continue
            used = db.execute("SELECT count(*) FROM intel_access WHERE mission_id=?", (mission["id"],)).fetchone()[0]
            plan = json.loads(mission["plan"])
            if used + plan["per_round"] > mission["max_requests"]:
                _close(db, mission, "completed", "Teto de consultas autorizado atingido.")
                continue
            try:
                enabled(db)
                project(db, mission["project_id"], True)
                if db.execute("SELECT count(*) FROM operations WHERE status IN ('running','queued','paused')").fetchone()[0] >= 16:
                    raise Problem(429, "Fila cheia.")
                if db.execute("SELECT count(*) FROM operations WHERE project_id=?", (mission["project_id"],)).fetchone()[0] >= 80:
                    raise Problem(409, "Limite de operações do projeto.")
            except Problem as exc:
                if exc.status == 409 and "Limite" in exc.detail:
                    _close(db, mission, "completed", "Limite de operações do projeto atingido.")
                else:
                    db.execute("UPDATE intel_missions SET next_round=? WHERE id=?", (t + 60, mission["id"]))
                continue
            number = mission["rounds"] + 1 + db.execute(
                "SELECT count(*) FROM intel_rounds WHERE mission_id=? AND number>?", (mission["id"], mission["rounds"])
            ).fetchone()[0]
            mission["plan"] = plan
            oid = uid()
            insert(
                db, "operations", id=oid, project_id=mission["project_id"], updated_at=now(),
                goal=f"Rodada {number} · {mission['target']}"[:500], kind="intel", authorized=True,
                criteria="Coletar somente o plano autorizado, graduar fontes, cruzar fatos e registrar lacunas.",
                document_ids="[]", status="queued", steps=encode(round_steps(mission, number)),
            )
            db.execute("INSERT INTO intel_rounds(project_id,mission_id,operation_id,number,created_at) VALUES(?,?,?,?,?)",
                       (mission["project_id"], mission["id"], oid, number, now()))
            db.execute("UPDATE intel_missions SET last_operation_id=?,next_round=NULL,updated_at=? WHERE id=?",
                       (oid, now(), mission["id"]))
            audit(db, mission["project_id"], "Rodada de inteligência iniciada", f"{mission['id'][:8]} · rodada {number}")
            created += 1
    return created


def after_round(db, mission, number, answered):
    """Decide a continuidade depois do relatório da rodada."""
    plan = mission["plan"]
    db.execute("UPDATE intel_missions SET rounds=?,failures=0,updated_at=? WHERE id=?", (number, now(), mission["id"]))
    current = one(db, "SELECT status FROM intel_missions WHERE id=?", mission["id"])["status"]
    if current != "active":
        return current
    used = db.execute("SELECT count(*) FROM intel_access WHERE mission_id=?", (mission["id"],)).fetchone()[0]
    if plan["stop_when_answered"] and answered:
        _close(db, mission, "completed", "Todos os requisitos de inteligência foram respondidos.")
    elif number >= mission["max_rounds"]:
        _close(db, mission, "completed", f"{number} de {mission['max_rounds']} rodadas concluídas.")
    elif _expired(mission):
        _close(db, mission, "completed", "Prazo da missão encerrado.")
    elif used + plan["per_round"] > mission["max_requests"]:
        _close(db, mission, "completed", "Teto de consultas autorizado atingido.")
    else:
        db.execute("UPDATE intel_missions SET next_round=? WHERE id=?", (time.time() + mission["cadence"], mission["id"]))
        return "active"
    return one(db, "SELECT status FROM intel_missions WHERE id=?", mission["id"])["status"]


def signal(db, pid, mid, action):
    from .. import operations

    mission = load(db, pid, mid)
    status = mission["status"]
    live = _live(db, mission["last_operation_id"])
    if action == "pause" and status == "active":
        if live:
            state = one(db, "SELECT status FROM operations WHERE id=?", mission["last_operation_id"])["status"]
            if state in ("queued", "running"):
                operations.signal(db, pid, mission["last_operation_id"], "pause")
        db.execute("UPDATE intel_missions SET status='paused',updated_at=? WHERE id=?", (now(), mid))
        audit(db, pid, "Missão pausada", mid[:8])
    elif action == "resume" and status == "paused":
        enabled(db)
        if _expired(mission):
            raise Problem(409, "O prazo da missão terminou. Crie uma nova missão.")
        if live:
            operations.signal(db, pid, mission["last_operation_id"], "resume")
            next_round = None
        else:
            next_round = time.time()
        db.execute("UPDATE intel_missions SET status='active',next_round=coalesce(next_round,?),updated_at=? WHERE id=?",
                   (next_round, now(), mid))
        audit(db, pid, "Missão retomada", mid[:8])
    elif action == "cancel" and status in ("active", "paused"):
        if live:
            operations.signal(db, pid, mission["last_operation_id"], "cancel")
        _close(db, mission, "cancelled", "Cancelada pelo proprietário.")
    elif action == "run" and status == "active" and not live:
        enabled(db)
        db.execute("UPDATE intel_missions SET next_round=?,updated_at=? WHERE id=?", (time.time(), now(), mid))
        audit(db, pid, "Rodada antecipada", mid[:8])
    else:
        raise Problem(409, "Ação indisponível no estado atual da missão.")


# Ativos próprios -----------------------------------------------------------------------------

def add_asset(db, domain):
    try:
        name = sources.registrable(asset_host(domain))
    except PublicError as exc:
        raise Problem(422, str(exc)) from None
    if db.execute("SELECT count(*) FROM intel_assets").fetchone()[0] >= 20:
        raise Problem(409, "Até 20 ativos próprios.")
    found = db.execute("SELECT * FROM intel_assets WHERE domain=?", (name,)).fetchone()
    if found:
        return dict(found)
    record = insert(db, "intel_assets", domain=name, token=secrets.token_hex(16), verified_at=None, checked_at=None)
    audit(db, None, "Ativo próprio declarado", name)
    return record


def asset_view(record):
    return dict(record, record_name=record["domain"], record_value="moki-verify=" + record["token"])
