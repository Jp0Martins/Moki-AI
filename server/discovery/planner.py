"""A prévia não abre conexões. A autorização sela exatamente o que foi exibido."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import time
from urllib.parse import urlsplit

from .. import geography, literature, models, open_sources, references
from ..capabilities.research import _fold, _minimize
from ..db import Problem, audit, enabled, encode, one, project, sha
from ..public_http import PublicError, article_url
from . import feeds

PROVIDERS = {
    **open_sources.PROVIDERS,
    **references.PROVIDERS,
    **literature.PROVIDERS,
    **geography.PROVIDERS,
    **feeds.SOURCES,
}
ALL = {**PROVIDERS, "article": feeds.ARTICLE}
_KEY = secrets.token_bytes(32)
TTL = 600
_SCOPE = "Pesquise um tema público, sem dados pessoais, endereços de sistemas ou pedidos de rastreamento."
_DENY = re.compile(
    r"[\x00-\x08\x0b-\x1f@<>{}\\]|(?:\w+\.)+(?:com|org|gov|tech|br|net|io|dev|local)\b"
    r"|(?:\d{1,3}\.){3}\d{1,3}\b|\d{6,}|\b(?:cpf|rg|cnpj|celular|whatsapp|telegram|"
    r"telefone|email|e-mail|senha|password|dados pessoais|contatos? pessoais|"
    r"endereco residencial|onde mora|onde vive|rastre\w+|stalk\w*|dossie|dox\w*|"
    r"localizar pessoa\w*|identifique a pessoa|perfil pessoal|perfis sociais|"
    r"quem (?:e|foi|sao|seria)|who (?:is|was|are)|onde (?:trabalha|estuda)|"
    r"historico pessoal|dados de contato|identidade real|geolocaliz\w*|placa de veiculo|"
    r"registro individual|login|endereco pessoal|phone number|home address|track (?:a |this )?person|"
    r"instagram|linkedin|facebook|tiktok|usuario de|credencia\w*|pentesting|"
    r"ataque cibernetico|reconhecimento de rede|enumerar servicos|escanear|scan|dns|cve|"
    r"vazad[oa]s?|credenciais|exploit\w*|shodan|nmap|rdap|whois|subdominios?|"
    r"portas abertas|ips?|hacking|pentest|varredura|phishing|invasao de|"
    r"vulnerabilidades? de|vulnerabilidades? em|token de acesso|https?|www|localhost)\b"
)
_SKIP = frozenset(
    """
a as de do das dos da de e o os para na no nos nas um uma uns umas em um com como quais qual
que quero saber voce por favor tudo me sua seu sobre mais sao foi tem ha sera e estao esta
quando onde quanto qual quanto quantas quantos porque veja indicar informe informa mostre
pesquise pesquisa traga ver busque procure encontre online internet web relacione explique
noticias noticia fontes fonte recentes recente atual atuais hoje ultimas ultimos publicacoes
resultados ultimos resumo sabemos mostram mostra dizem mudou dados existem propostas tratam
referentes abordam cadê existe esse essa ao aos anos relacionadas relacionadas relacao
buscar pesquisar pesquisar no a pelo pela ou descobertas leis lei projetos projeto estudos
estudo artigos artigo desse deste estes essas esses muito tambem relatorio desse os detalhada
what where how why is are on in of and the about search for news find recent new
""".split()
)
_SPECIAL = {
    "IPCA-15": r"\bipca[ -]?15\b",
    "IPCA": r"\bipca\b",
    "INPC": r"\binpc\b",
    "PIB": r"\bpib\b",
    "Selic": r"\bselic\b",
    "energia solar": r"\benergia solar\b",
    "inteligência artificial": r"\binteligencia artificial\b",
    "mudanças climáticas": r"\bmudancas climaticas\b",
    "inflação": r"\binflacao\b",
    "desemprego": r"\bdesemprego\b",
    "educação": r"\beducacao\b",
}


def _terms(question):
    country = geography.suggest(question)
    if country:
        return country
    quoted = re.search(r'["“]([^"”]{2,100})["”]', question)
    if quoted:
        return quoted[1]
    plain = _fold(question)
    for terms, pattern in _SPECIAL.items():
        if re.search(pattern, plain):
            return terms
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*", question)
    words = [
        w for idx, w in enumerate(words)
        if len(w) > 1 and not w.isdigit() and (
            _fold(w) not in _SKIP
            or _fold(w) == "sao" and idx + 1 < len(words) and (
                words[idx+1][0].isupper() or _fold(words[idx+1]) in ("paulo", "tome", "luis", "jose", "vicente", "caetano")
            )
        )
    ]
    if len(words) > 1:
        words = [w for w in words if _fold(w) not in ("brasil", "brasileira", "brasileiro")]
    return " ".join(dict.fromkeys(words[:4]))[:100].strip()


def _ipca_monthly(text):
    # O IPCA-15 representa uma janela de coleta própria.
    topic = re.sub(r"\bipca[ -]?15\b", "", _fold(text))
    return bool(re.search(r"\b(ipca|inflacao)\b", topic))


def _suggest(question, terms):
    country = geography.suggest(terms or question)
    if country:
        return ["worldbank", "ibge"] if country == "população Brasil" else ["worldbank"]
    topic = _fold(question + " " + terms)
    ordered = []
    if _ipca_monthly(topic):
        ordered += ["sidra", "ibge", "bcb"]
    elif re.search(r"\bipca[ -]?15\b", topic):
        ordered += ["ibge", "bcb", "ipea"]
    if re.search(
        r"\b(lei|leis|legislacao|pl|proposicoes|camara|propostas?|deputados|energia solar)\b",
        topic,
    ):
        ordered += ["camara", "ipea", "crossref"]
    if re.search(r"\b(bcb|selic|banco central|juros|credito|cambio|taxas?)\b", topic):
        ordered += ["bcb", "ibge", "ipea"]
    if re.search(r"\b(historic\w*|arquivo|antig\w+|passado|portugal)\b", topic):
        ordered += ["arquivo"]
    if re.search(
        r"\b(pib|renda|ibge|demografia|censo|populacao|desemprego|inpc|agricultura)\b", topic
    ):
        ordered += ["ibge", "ipea", "bcb"]
    if re.search(r"\b(noticias|manchetes|news|reportagens|imprensa|newsroom)\b", topic):
        ordered += ["gdelt", "ibge"]
    if re.search(
        r"\b(studies|science|research|review|artigos?|cientific\w*|saude|estudos?|medicine|diabetes|vacinas?|saude|medicina)\b",
        topic,
    ):
        ordered += ["europepmc", "crossref", "openalex", "gdelt"]
    ordered += ["ipea", "crossref", "ibge", "arquivo"]
    return list(dict.fromkeys(ordered))


def is_on(db, key):
    row = db.execute("SELECT enabled FROM switches WHERE id=?", ("web_" + key,)).fetchone()
    return not row or bool(row[0])


def inventory(settings):
    def public(key, item):
        return dict(
            id=key,
            enabled=settings.get("web_" + key, True),
            **{k: item[k] for k in ("name", "language", "purpose")},
        )

    return {
        "providers": [public(k, item) for k, item in PROVIDERS.items()],
        "reader": settings.get("web_article", True),
    }


def tools(settings):
    return [
        dict(
            id="web_" + key,
            **item,
            category="B",
            status="available",
            enabled=settings.get("web_" + key, True),
        )
        for key, item in ALL.items()
    ]


def switch(db, key, value):
    source = key.removeprefix("web_")
    if source not in ALL:
        raise Problem(403, "Fonte fora da lista configurável.")
    if not value:
        for providers, urls in db.execute("""SELECT w.providers,w.urls FROM web_cases w
                JOIN operations o ON w.operation_id=o.id AND w.project_id=o.project_id
                WHERE o.status IN ('running','queued','paused')"""):
            if source in json.loads(providers) or (source == "article" and json.loads(urls)):
                raise Problem(
                    409,
                    "Conclua ou cancele a pesquisa que utiliza esta fonte antes de desativá-la.",
                )
    db.execute(
        "INSERT INTO switches VALUES(?,?) ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
        (key, value),
    )
    audit(
        db,
        None,
        "Fonte configurada",
        ALL[source]["name"] + (" ativa" if value else " desativada"),
    )


def check_scope(question):
    if (
        _DENY.search(_fold(question))
        or _minimize(question) != question
        or not any(c.isalpha() for c in question)
        or any(not c.isprintable() and c != "\n" for c in question)
    ):
        raise Problem(422, _SCOPE)


def check(db, request):
    question = request.question
    check_scope(question)
    pid, cid = request.project_id, request.conversation_id
    if pid:
        project(db, pid, True)
    if cid:
        one(db, "SELECT id FROM conversations WHERE project_id=? AND id=?", pid, cid)
    try:
        urls = [article_url(url) for url in request.urls]
        if any(len(url) > 500 for url in urls):
            raise Problem(422, "Use um endereço final de até 500 caracteres.")
        if len(set(urls)) != len(urls):
            raise Problem(422, "Indique páginas distintas.")
        sources = request.providers
        if sources is None:
            sources = (
                []
                if urls
                else [key for key in _suggest(question, request.terms) if is_on(db, key)][:3]
            )
        if len(set(sources)) != len(sources) or any(key not in PROVIDERS for key in sources):
            raise Problem(422, "Escolha fontes disponíveis e distintas.")
        if not sources and not urls:
            raise Problem(422, "Selecione uma fonte de pesquisa ou informe uma página pública.")
        if (urls and not is_on(db, "article")) or any(not is_on(db, k) for k in sources):
            raise Problem(
                403, "Uma fonte está desativada. Ajuste a seleção ou revise Ferramentas."
            )
        terms = ""
        if sources:
            suggestion = request.terms or _terms(question)
            check_scope(suggestion)
            terms = open_sources.validate_terms(suggestion)
            if "worldbank" in sources:
                geography.plan(terms)
            if "sidra" in sources and not _ipca_monthly(terms + " " + question):
                raise Problem(
                    422,
                    "A série fixa do SIDRA só corresponde à variação mensal do IPCA. Escolha outra fonte para este tema.",
                )
    except PublicError as exc:
        raise Problem(422, str(exc)) from None
    local = models.available_local()
    calculate = "worldbank" in sources
    if request.synthesize and not local and not calculate:
        raise Problem(409, "A IA local está indisponível. Gere uma prévia sem síntese.")
    return dict(
        question=question,
        project_id=pid,
        conversation_id=cid,
        terms=terms,
        urls=urls,
        providers=sources,
        synthesize=not calculate and (local if request.synthesize is None else request.synthesize),
    )


def _sign(plan, epoch, nonce):
    return hmac.digest(_KEY, encode([plan, epoch, nonce]).encode(), "sha256").hex()


def preview(db, request):
    epoch = enabled(db)
    plan = check(db, request)
    nonce = str(int(time.time()) + TTL) + "." + secrets.token_hex(16)
    warnings = []
    if "worldbank" in plan["providers"]:
        warnings.append(geography.plan(plan["terms"]))
        warnings.append(
            "A resposta desta pesquisa usa cálculos locais sobre a série de população, sem geração de texto por IA. As demais fontes ficam disponíveis para consulta."
        )
    if "sidra" in plan["providers"]:
        warnings.append(
            "O SIDRA recebe uma consulta fixa dos três últimos meses disponíveis do IPCA nacional, sem os termos."
        )
    if any(k in ("europepmc", "gdelt") for k in plan["providers"]):
        warnings.append("Prefira termos curtos em inglês para GDELT e Europe PMC.")
    if "arquivo" in plan["providers"]:
        warnings.append(
            "O Arquivo.pt traz capturas históricas. Confira quando cada página foi preservada."
        )
    if plan["urls"]:
        warnings.append(
            "O leitor pede as regras do site e a página indicada, sem seguir links ou redirecionamentos."
        )
    return {
        **plan,
        "fingerprint": nonce + "." + _sign(plan, epoch, nonce),
        "warnings": warnings,
    }


def confirm(db, request):
    if not request.approved:
        raise Problem(403, "Confira e autorize a consulta pública.")
    epoch = enabled(db)
    nonce, signature = request.fingerprint.rsplit(".", 1)
    payload = request.model_dump(exclude={"approved", "fingerprint"})
    if (
        not hmac.compare_digest(signature, _sign(payload, epoch, nonce))
        or int(nonce.split(".")[0]) <= time.time()
        or db.execute(
            "SELECT 1 FROM web_cases WHERE fingerprint=?", (request.fingerprint,)
        ).fetchone()
    ):
        raise Problem(409, "Prévia alterada, expirada ou já utilizada.")
    if check(db, request) != payload:
        raise Problem(409, "O plano mudou. Revise as fontes e os termos.")
    return payload


def scope_digest(pid, oid, cid, question, item):
    """Vínculo durável contra troca ou corrupção acidental do plano entre etapas."""
    return sha(
        encode(
            [
                pid,
                oid,
                cid,
                question,
                item["terms"],
                item["providers"],
                item["urls"],
                bool(item["synthesize"]),
            ]
        ).encode()
    )


def steps(plan):
    items = []

    def add(action, name, **scope):
        items.append(dict(name=name, status="pending", action=action, **scope))

    add("scope", "Conferir os limites da pesquisa")
    for key in plan["providers"]:
        add("public_search", "Consultar " + PROVIDERS[key]["name"], provider=key)
    for index, url in enumerate(plan["urls"]):
        add(
            "public_read",
            "Ler publicação de " + urlsplit(url).hostname,
            provider="article",
            position=index,
        )
    add("public_assess", "Comparar recortes e verificar a procedência")
    if plan["synthesize"]:
        add("public_answer", "Responder com a IA local e conferir citações")
    add("report", "Registrar a resposta, as fontes e as lacunas")
    return items
