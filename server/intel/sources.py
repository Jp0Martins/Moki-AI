"""Conectores OSINT da V3. Destinos fixos por fonte. O conector só monta URLs e lê respostas.

Cada função recebe `get`, fornecido pelo motor da missão. O motor confere a autorização, reserva
a consulta, aplica o intervalo da fonte e o orçamento antes de cada GET. Nada que venha de uma
resposta escolhe um destino: identificadores derivados (CVE, cursor numérico, título de verbete)
são validados por expressão fixa e só alteram parâmetros de rotas já fixadas aqui.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import quote, urlencode, urlsplit

from defusedxml import ElementTree

from ..capabilities.policy import normalize, short
from ..capabilities.research import _fold
from ..contracts import safe
from ..discovery.analysis import _privacy, _suspicious
from ..open_sources import _invalid_number, _object
from ..public_http import PublicError, article_url

CVE = re.compile(r"CVE-(?:19|20)\d{2}-\d{4,7}")
QID = re.compile(r"Q[1-9]\d{0,9}")
_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


@dataclass(frozen=True)
class Item:
    provider: str
    kind: str
    title: str
    url: str
    text: str
    published: str = ""
    facts: tuple = ()
    data: dict = field(default_factory=dict, compare=False, hash=False)

    def as_dict(self):
        return dict(
            provider=self.provider,
            kind=self.kind,
            title=self.title,
            url=self.url,
            text=self.text,
            published=self.published,
            facts=[list(f) for f in self.facts],
            data=self.data,
        )


def _source(name, purpose, license, url, limitations, language, grade, spacing, hosts,
            types, requests, own=False):
    return dict(
        name=name, purpose=purpose, license=license, url=url, limitations=limitations,
        language=language, grade=grade, spacing=spacing, hosts=frozenset(hosts),
        types=tuple(types), requests=requests, own=own,
    )


ORG, EVENT, TECH, OWN = "organization", "event", "technology", "own_asset"

# Graus de confiabilidade da fonte na escala do Almirantado: A completamente confiável,
# B usualmente, C razoavelmente, D nem sempre, E pouco, F sem base para avaliar.
SOURCES = {
    "wikidata": _source(
        "Wikidata", "Identificar a entidade e reunir fatos estruturados (sede, fundação, setor, controladas, site oficial).",
        "CC0 1.0", "https://www.wikidata.org/wiki/Wikidata:Data_access",
        "Base colaborativa. Pode estar desatualizada ou incompleta. Pessoas não são aceitas como alvo.",
        "Multilíngue", "C", 1.5, {"www.wikidata.org"}, (ORG, EVENT, TECH), 3),
    "wikipedia": _source(
        "Wikipedia", "Resumo enciclopédico do verbete em inglês ou português.",
        "CC BY-SA 4.0 · atribuição ao verbete", "https://www.mediawiki.org/wiki/API:Extracts",
        "Introdução do verbete. Texto colaborativo, sujeito a edições.",
        "Inglês e português", "C", 1.5, {"en.wikipedia.org", "pt.wikipedia.org"}, (ORG, EVENT, TECH), 1),
    "rdap": _source(
        "RDAP · registro de domínios", "Datas de registro e expiração, registrador, servidores de nomes e DNSSEC do domínio declarado.",
        "Termos de cada registro", "https://www.icann.org/rdap",
        "Somente domínios de TLDs com servidor RDAP fixado. Contatos e titulares são descartados.",
        "Inglês", "A", 3, set(), (ORG, TECH, OWN), 1),
    "wayback": _source(
        "Internet Archive · Wayback", "Primeira e última captura arquivada do domínio declarado.",
        "Termos do Internet Archive", "https://archive.org/help/wayback_api.php",
        "Disponibilidade da captura mais próxima. Não comprova a data de criação do site.",
        "Inglês", "B", 3, {"archive.org"}, (ORG, TECH, OWN), 2),
    "kev": _source(
        "CISA KEV", "Vulnerabilidades com exploração confirmada, uso em ransomware e prazo de correção.",
        "CC0 1.0 · catálogo público da CISA", "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        "Catálogo completo baixado no máximo a cada seis horas e filtrado localmente por fabricante ou produto.",
        "Inglês", "A", 10, {"www.cisa.gov"}, (ORG, TECH, OWN), 1),
    "nvd": _source(
        "NVD · NIST", "CVEs publicados nos últimos 120 dias que mencionam o termo e o total histórico.",
        "Domínio público · NIST", "https://nvd.nist.gov/developers/vulnerabilities",
        "Busca por palavra-chave nas descrições. Pode incluir menções indiretas. Sem chave de API.",
        "Inglês", "A", 7, {"services.nvd.nist.gov"}, (ORG, TECH), 2),
    "epss": _source(
        "FIRST · EPSS", "Probabilidade estimada de exploração nos próximos 30 dias para os CVEs coletados.",
        "Uso livre com atribuição ao FIRST", "https://www.first.org/epss/api",
        "Consulta derivada só com identificadores CVE validados. Modelo estatístico, não confirma exploração.",
        "Inglês", "B", 2, {"api.first.org"}, (ORG, TECH), 1),
    "gdelt_doc": _source(
        "GDELT · Cobertura de 3 meses", "Artigos, volume diário e tom da cobertura jornalística global.",
        "GDELT · direitos dos veículos de origem", "https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/",
        "Índice automático. A data é de observação pelo índice. Limite de frequência rígido do serviço.",
        "Multilíngue", "C", 10, {"api.gdeltproject.org"}, (ORG, EVENT, TECH, OWN), 3),
    "hackernews": _source(
        "Hacker News", "Discussões técnicas mais relevantes sobre o tema.",
        "Termos da Y Combinator e da Algolia", "https://hn.algolia.com/api",
        "Comunidade técnica. Títulos e links enviados por usuários. Autores não são coletados.",
        "Inglês", "D", 2, {"hn.algolia.com"}, (ORG, EVENT, TECH, OWN), 1),
    "feed": _source(
        "Feeds oficiais indicados", "Comunicados e avisos de RSS ou Atom informados pelo proprietário.",
        "Termos de cada publicador", "https://www.rssboard.org/rss-specification",
        "Até quatro feeds HTTPS. Respeita robots.txt, sem redirecionamentos ou links seguidos.",
        "Vários", "C", 5, set(), (ORG, EVENT, TECH, OWN), 2),
    "dns": _source(
        "DNS público · ativo próprio", "SPF, DMARC, MX, CAA e servidores de nomes do domínio verificado.",
        "Google Public DNS · termos do serviço", "https://developers.google.com/speed/public-dns/docs/doh/json",
        "Somente domínios cujo controle foi provado por registro TXT.",
        "Técnico", "A", 1, {"dns.google"}, (OWN,), 5, own=True),
    "ct": _source(
        "Certificate Transparency · ativo próprio", "Certificados públicos emitidos para o domínio verificado e subdomínios.",
        "SSLMate Cert Spotter · camada gratuita", "https://sslmate.com/help/reference/ct_search_api_v1",
        "Até três páginas de emissões. Somente domínios verificados.",
        "Técnico", "A", 5, {"api.certspotter.com"}, (OWN,), 3, own=True),
    "headers": _source(
        "Cabeçalhos de segurança · ativo próprio", "Cabeçalhos HTTP declarativos da página inicial do domínio verificado.",
        "Leitura do próprio site", "https://owasp.org/www-project-secure-headers/",
        "Uma leitura da página inicial com robots.txt. Sem cookies, formulários ou outras rotas.",
        "Técnico", "A", 5, set(), (OWN,), 4, own=True),
}

# Os conectores da V2 continuam disponíveis com grau próprio.
LEGACY = {
    "crossref": ("B", 2, (ORG, EVENT, TECH)),
    "openalex": ("B", 2, (ORG, EVENT, TECH)),
    "europepmc": ("B", 2, (EVENT, TECH)),
    "camara": ("A", 2, (ORG, EVENT, TECH)),
    "ibge": ("A", 2, (EVENT,)),
    "bcb": ("A", 2, (EVENT,)),
    "ipea": ("B", 3, (EVENT,)),
    "arquivo": ("B", 3, (ORG, EVENT)),
    "gdelt": ("C", 8, (ORG, EVENT, TECH)),
}

# Servidores RDAP do arquivo de bootstrap da IANA, conferido em 12/12/2026.
RDAP = {
    "com": "https://rdap.verisign.com/com/v1/domain/",
    "net": "https://rdap.verisign.com/net/v1/domain/",
    "org": "https://rdap.publicinterestregistry.org/rdap/domain/",
    "br": "https://rdap.registro.br/domain/",
    "gov": "https://rdap.nic.gov/rdap/domain/",
    "info": "https://rdap.identitydigital.services/rdap/domain/",
    "ai": "https://rdap.identitydigital.services/rdap/domain/",
    "dev": "https://pubapi.registry.google/rdap/domain/",
    "app": "https://pubapi.registry.google/rdap/domain/",
    "uk": "https://rdap.nominet.uk/uk/domain/",
    "fr": "https://rdap.nic.fr/domain/",
    "cloud": "https://rdap.registry.cloud/rdap/domain/",
    "tech": "https://rdap.radix.host/rdap/domain/",
    "site": "https://rdap.radix.host/rdap/domain/",
    "online": "https://rdap.radix.host/rdap/domain/",
    "xyz": "https://rdap.centralnic.com/xyz/domain/",
    "biz": "https://rdap.nic.biz/domain/",
    "ar": "https://rdap.nic.ar/domain/",
    "ca": "https://rdap.ca.fury.ca/rdap/domain/",
    "au": "https://rdap.cctld.au/rdap/domain/",
    "in": "https://rdap.nixiregistry.in/rdap/domain/",
}
SOURCES["rdap"]["hosts"] = frozenset(urlsplit(u).hostname for u in RDAP.values())
_SECOND_LEVEL = frozenset(
    "com.br gov.br org.br net.br edu.br mil.br jus.br leg.br mp.br art.br eco.br blog.br "
    "co.uk org.uk ac.uk gov.uk me.uk com.au org.au gov.au edu.au com.ar gob.ar org.ar "
    "co.in gov.in org.in gc.ca".split()
)
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"

_PROPS = {
    "P31": "instância de",
    "P279": "subclasse de",
    "P17": "país",
    "P159": "sede",
    "P131": "localização administrativa",
    "P571": "fundação",
    "P576": "dissolução",
    "P856": "site oficial",
    "P452": "setor",
    "P101": "área de atuação",
    "P749": "organização-mãe",
    "P355": "subsidiária",
    "P1128": "funcionários",
    "P2139": "receita",
    "P2295": "lucro líquido",
    "P414": "bolsa de valores",
    "P1454": "forma jurídica",
    "P1056": "produto",
    "P361": "parte de",
    "P527": "composto de",
    "P585": "data",
    "P580": "início",
    "P582": "término",
    "P276": "local",
    "P828": "causa",
    "P1542": "efeito",
    "P275": "licença",
    "P277": "linguagem de programação",
    "P348": "versão",
    "P577": "data de publicação",
    "P1365": "substitui",
    "P1366": "substituído por",
}
# Propriedades que costumam apontar para pessoas ficam fora por minimização.
_HUMAN = "Q5"


def _json(response):
    mime = response.mime
    if not (mime == "application/json" or mime.endswith("+json")) or len(response.body) > 8 * 1024 * 1024:
        raise PublicError("A fonte não retornou dados estruturados.")
    try:
        return json.loads(
            response.body.decode("utf-8-sig"),
            object_pairs_hook=_object,
            parse_constant=_invalid_number,
        )
    except (ValueError, RecursionError):
        raise PublicError("A fonte devolveu uma resposta que não pôde ser interpretada.") from None


def _api(response):
    """JSON de APIs MediaWiki: erros de carga viram aviso temporário, sem repetir na hora."""
    data = _json(response)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        raise PublicError("A fonte está temporariamente ocupada. Nova tentativa na próxima rodada.")
    return data


def text(value, limit=4000):
    """Texto externo normalizado, sem contatos e sem controles. Nunca vira instrução."""
    if not isinstance(value, str):
        raise ValueError()
    clean = _privacy(safe(normalize(value[:60000], 60000)))
    return short(" ".join(clean.split()), limit)


def _day(value):
    """Data ISO a partir de formatos comuns das APIs. Rejeita datas fora de 1990..amanhã+1 ano."""
    if not isinstance(value, str) or not value:
        return ""
    match = _ISO.match(value.lstrip("+"))
    compact = re.fullmatch(r"(\d{4})(\d{2})(\d{2})(?:T?\d{6}Z?|\d{6})?", value)
    try:
        if match:
            parsed = date(int(match[1]), int(match[2]), int(match[3]))
        elif compact:
            parsed = date(int(compact[1]), int(compact[2]), int(compact[3]))
        else:
            parsed = parsedate_to_datetime(value).date()
    except (ValueError, TypeError, IndexError):
        return ""
    if not date(1800, 1, 1) <= parsed <= date.today() + timedelta(days=366):
        return ""
    return parsed.isoformat()


def registrable(host):
    labels = host.lower().rstrip(".").split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _https(url, pattern):
    if not isinstance(url, str) or len(url) > 500 or not re.fullmatch(pattern, url):
        raise ValueError()
    return url


# Wikidata ------------------------------------------------------------------------------------

def _wd_time(value):
    raw, precision = value.get("time", ""), value.get("precision", 11)
    match = re.fullmatch(r"\+(\d{4})-(\d{2})-(\d{2})T00:00:00Z", raw or "")
    if not match:
        return ""
    if precision <= 9 or match[2] == "00":
        return match[1]
    if precision == 10 or match[3] == "00":
        return f"{match[1]}-{match[2]}"
    return f"{match[1]}-{match[2]}-{match[3]}"


def _wd_qualifier_year(claim):
    for prop in ("P585", "P580"):
        for q in claim.get("qualifiers", {}).get(prop, [])[:1]:
            value = q.get("datavalue", {}).get("value")
            if isinstance(value, dict):
                return _wd_time(value)[:4]
    return ""


def _wd_values(claims, labels=None):
    """Lista (propriedade, valor bruto, qualificador de ano). Ignora valores depreciados."""
    out = []
    for prop in _PROPS:
        values = claims.get(prop, [])
        if not isinstance(values, list):
            continue
        preferred = [c for c in values if isinstance(c, dict) and c.get("rank") == "preferred"]
        chosen = preferred or [c for c in values if isinstance(c, dict) and c.get("rank") != "deprecated"]
        # Séries anuais (receita, funcionários): o valor mais recente primeiro.
        chosen = sorted(chosen, key=_wd_qualifier_year, reverse=True)
        for claim in chosen[: (3 if prop == "P348" else 8)]:
            snak = claim.get("mainsnak", {})
            if snak.get("snaktype") != "value":
                continue
            value = snak.get("datavalue", {}).get("value")
            out.append((prop, value, _wd_qualifier_year(claim)))
    return out


def _wd_label(entity, langs=("pt", "en")):
    labels = entity.get("labels", {}) if isinstance(entity, dict) else {}
    for lang in langs:
        item = labels.get(lang)
        if isinstance(item, dict) and isinstance(item.get("value"), str):
            return item["value"]
    return ""


def _number(amount):
    try:
        value = float(str(amount).lstrip("+"))
    except ValueError:
        return ""
    if value >= 1e9:
        return f"{value / 1e9:.1f} bilhões".replace(".", ",")
    if value >= 1e6:
        return f"{value / 1e6:.1f} milhões".replace(".", ",")
    return f"{value:,.0f}".replace(",", ".")


def wikidata(params, get, ctx=None):
    terms = params["terms"]
    qid = params.get("qid") or ""
    alternatives = []
    if not qid:
        url = "https://www.wikidata.org/w/api.php?" + urlencode(dict(
            action="wbsearchentities", search=terms, language="en", uselang="pt",
            type="item", limit=6, format="json"))
        found = _api(get(url)).get("search", [])
        if not isinstance(found, list) or not found:
            return []
        folded = _fold(terms)
        ranked = sorted(
            (r for r in found if isinstance(r, dict) and QID.fullmatch(str(r.get("id", "")))),
            key=lambda r: (_fold(str(r.get("label", ""))) != folded,
                           _fold(str(r.get("match", {}).get("text", ""))) != folded),
        )
        if not ranked:
            return []
        qid = ranked[0]["id"]
        for r in ranked[1:5]:
            try:
                alternatives.append(dict(id=r["id"], label=text(str(r.get("label", "")), 120),
                                         description=text(str(r.get("description", "") or "sem descrição"), 160)))
            except (ValueError, KeyError):
                continue
    if not QID.fullmatch(qid):
        raise PublicError("Identificador Wikidata inválido.")
    url = "https://www.wikidata.org/w/api.php?" + urlencode(dict(
        action="wbgetentities", ids=qid, props="labels|descriptions|aliases|claims|sitelinks",
        languages="pt|en", sitefilter="enwiki|ptwiki", format="json"))
    entity = _api(get(url)).get("entities", {}).get(qid)
    if not isinstance(entity, dict) or "missing" in entity:
        return []
    claims = entity.get("claims", {})
    kinds = [c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
             for c in claims.get("P31", []) if isinstance(c, dict)]
    label = text(_wd_label(entity) or terms, 160)
    if _HUMAN in kinds:
        # O alvo é uma pessoa. A missão é bloqueada pelo motor; nenhum fato é guardado.
        return [Item("wikidata", "bloqueio", label, f"https://www.wikidata.org/wiki/{qid}",
                     "A entidade correspondente é uma pessoa. Pessoas não são alvo do Moki.",
                     data=dict(qid=qid, person=True))]
    values = _wd_values(claims)
    refs = sorted({v["id"] for _, v, _ in values if isinstance(v, dict) and QID.fullmatch(str(v.get("id", "")))}
                  | {v["unit"].rsplit("/", 1)[-1] for _, v, _ in values
                     if isinstance(v, dict) and QID.fullmatch(str(v.get("unit", "")).rsplit("/", 1)[-1])})
    names = {}
    if refs:
        url = "https://www.wikidata.org/w/api.php?" + urlencode(dict(
            action="wbgetentities", ids="|".join(refs[:50]), props="labels", languages="pt|en",
            format="json"))
        for key, value in _api(get(url)).get("entities", {}).items():
            if QID.fullmatch(key):
                names[key] = _wd_label(value)
    facts, websites = [], []
    for prop, value, year in values:
        shown = ""
        if isinstance(value, dict) and value.get("entity-type") == "item":
            shown = names.get(value.get("id"), "")
        elif isinstance(value, dict) and "time" in value:
            shown = _wd_time(value)
        elif isinstance(value, dict) and "amount" in value:
            unit = str(value.get("unit", "1")).rsplit("/", 1)[-1]
            shown = _number(value["amount"])
            if unit != "1" and names.get(unit):
                shown += " " + names[unit]
            if year:
                shown += f" ({year})"
        elif isinstance(value, str):
            shown = value
            if prop == "P856":
                # A minimização remove URLs do texto. O fato guarda somente o domínio.
                host = (urlsplit(value).hostname or "").lower()
                shown = host
                if host and re.fullmatch(r"[a-z0-9.-]{3,253}", host):
                    websites.append(host)
        elif isinstance(value, dict) and "text" in value:
            shown = value["text"]
        try:
            if shown:
                facts.append((_PROPS[prop], text(shown, 160)))
        except ValueError:
            continue
    description = _wd_label({"labels": entity.get("descriptions", {})}) or ""
    aliases = []
    for lang in ("pt", "en"):
        for a in entity.get("aliases", {}).get(lang, [])[:6]:
            if isinstance(a, dict) and isinstance(a.get("value"), str):
                aliases.append(a["value"][:80])
    sitelinks = {k: v["title"] for k, v in entity.get("sitelinks", {}).items()
                 if k in ("enwiki", "ptwiki") and isinstance(v, dict) and isinstance(v.get("title"), str)
                 and 0 < len(v["title"]) <= 200}
    body = (description + ". " if description else "") + "; ".join(f"{k}: {v}" for k, v in facts)
    return [Item(
        "wikidata", "perfil estruturado", label + (" · " + description if description else ""),
        f"https://www.wikidata.org/wiki/{qid}", text(body or label, 4000),
        facts=tuple(facts),
        data=dict(qid=qid, label=label, aliases=sorted(set(aliases))[:10], sitelinks=sitelinks,
                  websites=sorted(set(websites))[:5], alternatives=alternatives, person=False,
                  modified=_day(entity.get("modified", ""))),
    )]


# Wikipedia -----------------------------------------------------------------------------------

def wikipedia(params, get, ctx=None):
    lang = params.get("lang", "en")
    if lang not in ("en", "pt"):
        raise PublicError("Idioma não suportado.")
    title = params["terms"]
    for item in (ctx or []):
        link = item.get("data", {}).get("sitelinks", {}).get(lang + "wiki") if isinstance(item, dict) else None
        if isinstance(link, str) and 0 < len(link) <= 200:
            title = link
            break
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urlencode(dict(
        action="query", prop="extracts|info|pageprops", exintro=1, explaintext=1, inprop="url",
        titles=title, format="json", redirects=1, formatversion=2))
    pages = _api(get(url)).get("query", {}).get("pages", [])
    if not isinstance(pages, list) or not pages:
        return []
    page = pages[0]
    if not isinstance(page, dict) or page.get("missing") or not page.get("extract"):
        return []
    link = _https(str(page.get("fullurl", "")), rf"https://{lang}\.wikipedia\.org/wiki/[^\s?#<>\"]+")
    flags = {}
    if isinstance(page.get("pageprops"), dict) and "disambiguation" in page["pageprops"]:
        flags["disambiguation"] = True
    return [Item(
        "wikipedia", "verbete enciclopédico", text(str(page.get("title", title)), 160), link,
        text(page["extract"], 4500), data=dict(lang=lang, touched=_day(str(page.get("touched", ""))), **flags),
    )]


# RDAP ----------------------------------------------------------------------------------------

def rdap_url(domain):
    base = RDAP.get(domain.rsplit(".", 1)[-1])
    if not base:
        raise PublicError("Não há servidor RDAP fixado para este domínio de topo.")
    return base + quote(domain, safe=".-")


def rdap(params, get, ctx=None):
    domain = registrable(params["domain"])
    data = _json(get(rdap_url(domain)))
    if not isinstance(data, dict) or data.get("objectClassName") != "domain":
        return []
    events = {}
    for e in data.get("events", [])[:20]:
        if isinstance(e, dict) and isinstance(e.get("eventAction"), str):
            day = _day(str(e.get("eventDate", "")))
            if day:
                events[e["eventAction"].lower()] = day
    servers = sorted({str(n.get("ldhName", "")).lower().rstrip(".") for n in data.get("nameservers", [])[:13]
                      if isinstance(n, dict) and re.fullmatch(r"[a-z0-9.-]{3,253}", str(n.get("ldhName", "")).lower())})
    registrar = ""
    for entity in data.get("entities", [])[:12]:
        if isinstance(entity, dict) and "registrar" in entity.get("roles", []):
            for card in (entity.get("vcardArray") or [None, []])[1][:20]:
                if isinstance(card, list) and len(card) == 4 and card[0] == "fn" and isinstance(card[3], str):
                    registrar = card[3][:120]
    status = [s for s in data.get("status", [])[:12] if isinstance(s, str) and re.fullmatch(r"[a-z ]{3,60}", s)]
    signed = data.get("secureDNS", {}).get("delegationSigned") if isinstance(data.get("secureDNS"), dict) else None
    facts = []
    labels = {"registration": "registro do domínio", "expiration": "expiração do domínio",
              "last changed": "última alteração do domínio"}
    for action, label in labels.items():
        if action in events:
            facts.append((label, events[action]))
    if registrar:
        facts.append(("registrador", text(registrar, 120)))
    if servers:
        facts.append(("servidores de nomes", ", ".join(servers[:6])))
    if signed is not None:
        facts.append(("DNSSEC", "ativo" if signed else "inativo"))
    if status:
        facts.append(("status do domínio", ", ".join(status)))
    body = f"Registro público do domínio {domain}. " + "; ".join(f"{k}: {v}" for k, v in facts)
    return [Item("rdap", "registro de domínio", f"Registro de {domain}", rdap_url(domain), text(body),
                 published=events.get("registration", ""), facts=tuple(facts),
                 data=dict(domain=domain, events=events, nameservers=servers, registrar=registrar,
                           dnssec=signed, status=status))]


# Wayback -------------------------------------------------------------------------------------

def _snapshot(get, domain, stamp=None):
    query = {"url": domain}
    if stamp:
        query["timestamp"] = stamp
    data = _json(get("https://archive.org/wayback/available?" + urlencode(query),
                     fields=frozenset({"url"}), seconds=30))
    closest = data.get("archived_snapshots", {}).get("closest") if isinstance(data, dict) else None
    if not isinstance(closest, dict) or not closest.get("available"):
        return ""
    ts = str(closest.get("timestamp", ""))
    return ts if re.fullmatch(r"(19|20)\d{12}", ts) else ""


def wayback(params, get, ctx=None):
    domain = params["domain"]
    first = _snapshot(get, domain, "19960101")
    last = _snapshot(get, domain)
    if not first and not last:
        return [Item("wayback", "histórico de arquivo", f"Arquivo de {domain}",
                     f"https://web.archive.org/web/2/{domain}/",
                     f"O Internet Archive não informou capturas disponíveis para {domain}.",
                     data=dict(domain=domain, first="", last=""))]
    facts = []
    if first:
        facts.append(("primeira captura arquivada", _day(first)))
    if last:
        facts.append(("captura arquivada mais recente", _day(last)))
    body = f"Internet Archive para {domain}. " + "; ".join(f"{k}: {v}" for k, v in facts) + (
        ". A captura mostra que o site existia nessa data, não quando foi criado.")
    return [Item("wayback", "histórico de arquivo", f"Arquivo de {domain}",
                 f"https://web.archive.org/web/{first or last}/{domain}/", text(body),
                 published=_day(first or last), facts=tuple(facts),
                 data=dict(domain=domain, first=_day(first), last=_day(last)))]


# Vulnerabilidades ----------------------------------------------------------------------------

def _tokens(value):
    return [t for t in re.findall(r"[a-z0-9]+", _fold(value)) if len(t) >= 3]


def _matches(names, vendor, product, by_product):
    vend, prod = set(_tokens(vendor)), set(_tokens(product))
    for name in names:
        tokens = _tokens(name)
        if not tokens:
            continue
        if not by_product and (_fold(name) == _fold(vendor) or set(tokens) <= vend):
            return True
        if by_product and (set(tokens) <= prod or set(tokens) <= vend | prod and len(tokens) > 1):
            return True
    return False


def kev(params, get, ctx=None):
    names = [params["terms"], *params.get("aliases", [])][:6]
    products = params.get("products", [])
    data = _json(get(KEV_URL, limit=8 * 1024 * 1024, seconds=45))
    rows = data.get("vulnerabilities") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) > 20000:
        raise PublicError("Catálogo KEV em formato inesperado.")
    found = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cve, vendor, product = (str(row.get(k, "")) for k in ("cveID", "vendorProject", "product"))
        if not CVE.fullmatch(cve):
            continue
        if _matches(names, vendor, product, False) or (products and _matches(products, vendor, product, True)):
            found.append(row)
    found.sort(key=lambda r: str(r.get("dateAdded", "")), reverse=True)
    items = []
    ransomware = sum(str(r.get("knownRansomwareCampaignUse", "")).lower() == "known" for r in found)
    version = str(data.get("catalogVersion", ""))[:20]
    summary = (
        f"Catálogo KEV {version} com {len(rows)} entradas. {len(found)} correspondem ao alvo"
        + (f"; {ransomware} com uso conhecido em campanhas de ransomware" if found else "")
        + (f"; inclusão mais recente em {_day(str(found[0].get('dateAdded', '')))}" if found else "")
        + "."
    )
    items.append(Item("kev", "catálogo KEV", "CISA KEV · síntese do catálogo", KEV_URL.replace(
        "/sites/default/files/feeds/known_exploited_vulnerabilities.json", "/known-exploited-vulnerabilities-catalog"),
        text(summary), published=_day(str(data.get("dateReleased", ""))),
        data=dict(total=len(rows), matched=len(found), ransomware=ransomware, version=version)))
    for row in found[:40]:
        try:
            cve = row["cveID"]
            ransom = str(row.get("knownRansomwareCampaignUse", "")).lower() == "known"
            name = text(str(row.get("vulnerabilityName", cve)), 200)
            description = text(str(row.get("shortDescription", "")) or name, 1200)
            due = _day(str(row.get("dueDate", "")))
            added = _day(str(row.get("dateAdded", "")))
            cwes = [c for c in row.get("cwes", []) if isinstance(c, str) and re.fullmatch(r"CWE-\d{1,5}", c)][:3]
            facts = [("CVE", cve), ("produto", text(str(row.get("product", "")), 80)),
                     ("uso em ransomware", "conhecido" if ransom else "não confirmado")]
            if due:
                facts.append(("prazo de correção CISA", due))
            if cwes:
                facts.append(("CWE", ", ".join(cwes)))
            items.append(Item(
                "kev", "vulnerabilidade explorada", f"{cve} · {name}",
                f"https://nvd.nist.gov/vuln/detail/{cve}", description, published=added,
                facts=tuple(facts),
                data=dict(cve=cve, vendor=text(str(row.get("vendorProject", "")), 80),
                          product=text(str(row.get("product", "")), 80), ransomware=ransom,
                          due=due, added=added, cwes=cwes),
            ))
        except (ValueError, KeyError):
            continue
    return items


def _cvss(metrics):
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        for metric in (metrics or {}).get(key, [])[:1]:
            data = metric.get("cvssData", {}) if isinstance(metric, dict) else {}
            score = data.get("baseScore")
            severity = data.get("baseSeverity") or metric.get("baseSeverity", "")
            if isinstance(score, (int, float)) and 0 <= score <= 10:
                return float(score), str(severity)[:12], key.removeprefix("cvssMetric")
    return None, "", ""


def nvd(params, get, ctx=None):
    term = params["terms"]
    base = "https://services.nvd.nist.gov/rest/json/cves/2.0?"
    total = _json(get(base + urlencode(dict(keywordSearch=term, resultsPerPage=1)), seconds=30))
    end = datetime.now(UTC).date()
    start = end - timedelta(days=119)
    recent = _json(get(base + urlencode(dict(
        keywordSearch=term, pubStartDate=start.isoformat() + "T00:00:00.000",
        pubEndDate=end.isoformat() + "T23:59:59.999", resultsPerPage=40)), seconds=30))
    count = total.get("totalResults") if isinstance(total, dict) else None
    rows = recent.get("vulnerabilities", []) if isinstance(recent, dict) else []
    items = [Item("nvd", "síntese NVD", f"NVD · {term}", "https://nvd.nist.gov/vuln/search",
                  text(f"A NVD lista {count if isinstance(count, int) else 'um número não informado de'} CVEs com o termo "
                       f"{term} no histórico e {recent.get('totalResults', len(rows))} publicados entre {start} e {end}."),
                  published=end.isoformat(),
                  data=dict(term=term, total=count if isinstance(count, int) else None,
                            recent=recent.get("totalResults", len(rows)), window=[start.isoformat(), end.isoformat()]))]
    for row in rows[:40]:
        cve = row.get("cve", {}) if isinstance(row, dict) else {}
        cid = str(cve.get("id", ""))
        if not CVE.fullmatch(cid):
            continue
        try:
            description = next((d["value"] for d in cve.get("descriptions", [])
                                if isinstance(d, dict) and d.get("lang") == "en"), "")
            score, severity, version = _cvss(cve.get("metrics"))
            cwes = sorted({d.get("value") for w in cve.get("weaknesses", [])[:4] if isinstance(w, dict)
                           for d in w.get("description", [])[:3]
                           if isinstance(d, dict) and re.fullmatch(r"CWE-\d{1,5}", str(d.get("value")))})[:3]
            facts = [("CVE", cid), ("estado NVD", text(str(cve.get("vulnStatus", "")), 40))]
            if score is not None:
                label = {"V40": "4.0", "V31": "3.1", "V30": "3.0", "V2": "2.0"}.get(version, "")
                facts.append(("CVSS", f"{score:.1f} {severity} (v{label})" if label else f"{score:.1f}"))
            if cwes:
                facts.append(("CWE", ", ".join(cwes)))
            title = f"{cid}" + (f" · CVSS {score:.1f} {severity}" if score is not None else "")
            items.append(Item("nvd", "vulnerabilidade", title, f"https://nvd.nist.gov/vuln/detail/{cid}",
                              text(description or cid, 1500), published=_day(str(cve.get("published", ""))),
                              facts=tuple(facts),
                              data=dict(cve=cid, cvss=score, severity=severity, cwes=cwes)))
        except (ValueError, KeyError, TypeError):
            continue
    return items


def epss(params, get, ctx=None):
    cves = []
    for item in ctx or []:
        cid = item.get("data", {}).get("cve") if isinstance(item, dict) else None
        if isinstance(cid, str) and CVE.fullmatch(cid):
            cves.append(cid)
    cves = list(dict.fromkeys([*params.get("cves", []), *cves]))[:90]
    if not cves:
        return []
    data = _json(get("https://api.first.org/data/v1/epss?" + urlencode({"cve": ",".join(cves)})))
    scores = {}
    stamp = ""
    for row in data.get("data", [])[:120] if isinstance(data, dict) else []:
        try:
            cid = row["cve"]
            value, pct = float(row["epss"]), float(row["percentile"])
        except (KeyError, TypeError, ValueError):
            continue
        if CVE.fullmatch(str(cid)) and 0 <= value <= 1 and 0 <= pct <= 1:
            scores[cid] = dict(epss=round(value, 5), percentile=round(pct, 5))
            stamp = _day(str(row.get("date", ""))) or stamp
    if not scores:
        return []
    top = sorted(scores.items(), key=lambda kv: -kv[1]["epss"])[:10]
    body = "Probabilidade estimada de exploração em 30 dias (EPSS): " + "; ".join(
        f"{c} {v['epss'] * 100:.1f}% (percentil {v['percentile'] * 100:.0f})" for c, v in top) + "."
    return [Item("epss", "probabilidade de exploração", f"EPSS · {len(scores)} CVEs",
                 "https://www.first.org/epss/", text(body), published=stamp,
                 data=dict(scores=scores, date=stamp))]


# Cobertura jornalística e comunidade --------------------------------------------------------

def _gdelt_query(terms):
    return '"' + terms + '"' if " " in terms else terms


def _optional(fetch, notes, label):
    """Uma consulta do GDELT que pode falhar sozinha sem descartar as demais."""
    try:
        return fetch()
    except PublicError as exc:
        notes.append(f"{label}: {exc}")
        return {}


def gdelt_doc(params, get, ctx=None):
    terms = params["terms"]
    base = "https://api.gdeltproject.org/api/v2/doc/doc?"
    items, notes = [], []
    articles = _optional(lambda: _json(get(base + urlencode(dict(
        query=_gdelt_query(terms), mode="artlist", maxrecords=40, format="json", timespan="3m",
        sort="datedesc")), seconds=30)), notes, "lista de artigos de 3 meses")
    if not articles:
        # API de contexto do mesmo serviço: janela de 72 h, aceita quando a DOC limita a frequência.
        articles = _optional(lambda: _json(get("https://api.gdeltproject.org/api/v2/context/context?" + urlencode(dict(
            query=_gdelt_query(terms), mode="artlist", maxrecords=40, format="json", timespan="72h")), seconds=30)),
            notes, "lista de artigos de 72 h")
        if articles:
            notes.append("Artigos obtidos pela API de contexto do GDELT (últimas 72 h).")
    per_host = {}
    for row in (articles.get("articles") or [])[:60] if isinstance(articles, dict) else []:
        if not isinstance(row, dict):
            continue
        try:
            url = article_url(str(row.get("url", "")))
            host = urlsplit(url).hostname
            if len(url) > 500 or per_host.get(host, 0) >= 2:
                continue
            title = text(str(row.get("title", "")), 220)
            if len(title) < 12:
                continue
            seen = _day(str(row.get("seendate", "")))
            lang = text(str(row.get("language", "") or "?"), 30)
            country = text(str(row.get("sourcecountry", "") or "?"), 40)
            per_host[host] = per_host.get(host, 0) + 1
            items.append(Item("gdelt_doc", "notícia", title, url,
                              text(f"{title}. Veículo {host}, idioma {lang}, país de origem {country}."),
                              published=seen, data=dict(host=host, language=lang, country=country)))
        except (PublicError, ValueError):
            continue
        if len(items) >= 30:
            break
    volume = _optional(lambda: _json(get(base + urlencode(dict(
        query=_gdelt_query(terms), mode="timelinevolraw", format="json", timespan="3m")), seconds=30)),
        notes, "volume diário")
    series = []
    for line in (volume.get("timeline") or [])[:2] if isinstance(volume, dict) else []:
        for point in (line.get("data") or [])[:200] if isinstance(line, dict) else []:
            day = _day(str(point.get("date", ""))) if isinstance(point, dict) else ""
            value = point.get("value") if isinstance(point, dict) else None
            norm = point.get("norm", 0) if isinstance(point, dict) else 0
            if day and isinstance(value, int) and value >= 0:
                series.append([day, value, norm if isinstance(norm, int) else 0])
        break
    tone = _optional(lambda: _json(get(base + urlencode(dict(
        query=_gdelt_query(terms), mode="tonechart", format="json", timespan="3m")), seconds=30)),
        notes, "tom da cobertura")
    bins = []
    for row in (tone.get("tonechart") or [])[:60] if isinstance(tone, dict) else []:
        if isinstance(row, dict) and isinstance(row.get("bin"), int) and isinstance(row.get("count"), int):
            bins.append([row["bin"], row["count"]])
    total = sum(c for _, c in bins)
    average = round(sum(b * c for b, c in bins) / total, 2) if total else None
    if series or bins:
        days = len(series)
        articles_total = sum(v for _, v, _ in series)
        items.append(Item(
            "gdelt_doc", "tendência de cobertura", f"Cobertura de {terms} em 3 meses",
            "https://api.gdeltproject.org/api/v2/doc/doc",
            text(f"O GDELT observou {articles_total} artigos em {days} dias sobre {terms}"
                 + (f", com tom médio de {average}" if average is not None else "") + "."),
            published=series[-1][0] if series else "",
            data=dict(series=series, tone=average, bins=bins, total=articles_total),
        ))
    if not items:
        raise PublicError(notes[0].split(": ", 1)[-1] if notes else "O GDELT não retornou artigos.")
    return items, notes


def hackernews(params, get, ctx=None):
    data = _json(get("https://hn.algolia.com/api/v1/search?" + urlencode(
        dict(query=params["terms"], tags="story", hitsPerPage=20))))
    items = []
    for hit in (data.get("hits") or [])[:20] if isinstance(data, dict) else []:
        if not isinstance(hit, dict):
            continue
        try:
            oid = str(hit.get("objectID", ""))
            if not re.fullmatch(r"[1-9]\d{0,9}", oid):
                continue
            title = text(str(hit.get("title") or ""), 220)
            if len(title) < 8:
                continue
            link = str(hit.get("url") or "")
            try:
                link = article_url(link) if link.startswith("https://") else ""
            except PublicError:
                link = ""
            url = link or f"https://news.ycombinator.com/item?id={oid}"
            points = hit.get("points") if isinstance(hit.get("points"), int) else 0
            comments = hit.get("num_comments") if isinstance(hit.get("num_comments"), int) else 0
            host = urlsplit(link).hostname if link else "news.ycombinator.com"
            items.append(Item("hackernews", "discussão técnica", title, url,
                              text(f"{title}. {points} pontos e {comments} comentários no Hacker News. Link para {host}."),
                              published=_day(str(hit.get("created_at", ""))),
                              data=dict(points=points, comments=comments, host=host, discussion=oid)))
        except ValueError:
            continue
    return items


class _Strip(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _plain(value):
    parser = _Strip()
    parser.feed(value[:20000])
    return " ".join("".join(parser.parts).split())


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def feed(params, get, ctx=None):
    url = params["url"]
    response = get(url, purpose="feed")
    if len(response.body) > 2 * 1024 * 1024:
        raise PublicError("Feed acima do limite.")
    try:
        root = ElementTree.fromstring(response.body, forbid_dtd=True)
    except Exception:
        raise PublicError("O feed não pôde ser interpretado com segurança.") from None
    entries = [e for e in root.iter() if _local(e.tag) in ("item", "entry")][:25]
    host = urlsplit(url).hostname
    items = []
    for entry in entries:
        fields = {}
        for child in entry:
            name = _local(child.tag)
            if name == "link" and child.get("href"):
                fields.setdefault("link", child.get("href"))
            elif child.text and name not in fields:
                fields[name] = child.text
        try:
            title = text(_plain(fields.get("title", "")), 220)
            if len(title) < 6:
                continue
            link = fields.get("link", "").strip()
            try:
                link = article_url(link) if link.startswith("https://") else url
            except PublicError:
                link = url
            stamp = _day(fields.get("pubdate") or fields.get("published") or fields.get("updated")
                         or fields.get("date") or "")
            summary = _plain(fields.get("description") or fields.get("summary") or fields.get("content") or "")
            body = text(title + ". " + summary, 1500)
            items.append(Item("feed", "comunicado", title, link, body, published=stamp,
                              data=dict(feed=url, host=host, suspicious=_suspicious(body))))
        except ValueError:
            continue
        if len(items) >= 20:
            break
    return items


# Ativos próprios -----------------------------------------------------------------------------

def _resolve(get, name, kind):
    data = _json(get("https://dns.google/resolve?" + urlencode(dict(name=name, type=kind))))
    if not isinstance(data, dict) or data.get("Status") not in (0, 3):
        raise PublicError("O resolvedor público não confirmou a consulta.")
    out = []
    for answer in (data.get("Answer") or [])[:30]:
        if isinstance(answer, dict) and isinstance(answer.get("data"), str):
            out.append(answer["data"].strip().strip('"')[:400])
    return out


def txt_records(domain, get):
    return _resolve(get, domain, "TXT")


def dns(params, get, ctx=None):
    domain = params["domain"]
    root = _resolve(get, domain, "TXT")
    dmarc = _resolve(get, "_dmarc." + domain, "TXT")
    mx = _resolve(get, domain, "MX")
    caa = _resolve(get, domain, "CAA")
    ns = _resolve(get, domain, "NS")
    spf = [r for r in root if r.lower().startswith("v=spf1")]
    policy = [r for r in dmarc if r.lower().startswith("v=dmarc1")]
    facts = [("SPF", spf[0] if spf else "ausente"), ("DMARC", policy[0] if policy else "ausente"),
             ("MX", ", ".join(sorted(m.split()[-1].rstrip(".") for m in mx if m)[:6]) or "ausente"),
             ("CAA", "; ".join(caa[:4]) or "ausente"),
             ("NS", ", ".join(sorted(n.rstrip(".") for n in ns)[:6]) or "ausente")]
    facts = [(k, text(v, 300)) for k, v in facts]
    return [Item("dns", "dns", f"DNS de {domain}", f"https://dns.google/query?name={domain}",
                 text(f"Registros públicos de {domain}. " + "; ".join(f"{k}: {v}" for k, v in facts)),
                 published=date.today().isoformat(), facts=tuple(facts),
                 data=dict(domain=domain, spf=spf, dmarc=policy, mx=mx[:10], caa=caa[:10], ns=ns[:10]))]


def ct(params, get, ctx=None):
    domain = params["domain"]
    after = ""
    names, total, active, expiring = set(), 0, 0, []
    today = datetime.now(UTC)
    for _ in range(3):
        query = dict(domain=domain, include_subdomains="true", expand="dns_names")
        if after:
            query["after"] = after
        rows = _json(get("https://api.certspotter.com/v1/issuances?" + urlencode(query), seconds=30))
        if not isinstance(rows, list) or not rows:
            break
        for row in rows[:1000]:
            if not isinstance(row, dict):
                continue
            total += 1
            for name in row.get("dns_names", [])[:100]:
                if isinstance(name, str) and re.fullmatch(r"(\*\.)?[a-z0-9.-]{1,253}", name.lower()) and (
                        name.lower() == domain or name.lower().endswith("." + domain)):
                    names.add(name.lower())
            try:
                end = datetime.fromisoformat(str(row.get("not_after", "")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if end > today:
                active += 1
                if end - today < timedelta(days=14):
                    expiring.append(end.date().isoformat())
        after = str(rows[-1].get("id", "")) if isinstance(rows[-1], dict) else ""
        if len(rows) < 100 or not re.fullmatch(r"[1-9]\d{0,19}", after):
            break
    listed = sorted(names)[:200]
    return [Item("ct", "certificados", f"Certificados públicos de {domain}", "https://sslmate.com/ct_search_api/",
                 text(f"{total} emissões públicas encontradas para {domain} e subdomínios; {active} ainda válidas; "
                      f"{len(listed)} nomes distintos: " + ", ".join(listed[:40])),
                 published=date.today().isoformat(),
                 data=dict(domain=domain, total=total, active=active, hostnames=listed,
                           expiring=sorted(expiring)[:20]))]


def headers(params, get, ctx=None):
    domain = params["domain"]
    host = domain
    hops = []
    for _ in range(2):
        response = get("https://" + host + "/", purpose="asset")
        found = {k: v for k, v in response.headers}
        hops.append(dict(host=host, status=response.status, headers=found))
        location = found.get("location", "")
        target = urlsplit(location).hostname if location.startswith("https://") else None
        if 300 <= response.status < 400 and target and target != host and (
                target == domain or target.endswith("." + domain)):
            host = target
            continue
        break
    final = hops[-1]
    present = sorted(k for k in final["headers"] if k not in ("location", "server", "x-powered-by"))
    facts = [("status HTTP", str(final["status"])), ("página analisada", final["host"]),
             ("cabeçalhos de segurança", ", ".join(present) or "nenhum")]
    for leak in ("server", "x-powered-by"):
        if leak in final["headers"]:
            facts.append((leak, text(final["headers"][leak], 120)))
    return [Item("headers", "cabeçalhos", f"Cabeçalhos de {final['host']}", "https://" + final["host"] + "/",
                 text("; ".join(f"{k}: {v}" for k, v in facts)), published=date.today().isoformat(),
                 facts=tuple((k, text(v, 200)) for k, v in facts),
                 data=dict(domain=domain, hops=hops))]


COLLECTORS: dict[str, Callable] = dict(
    wikidata=wikidata, wikipedia=wikipedia, rdap=rdap, wayback=wayback, kev=kev, nvd=nvd,
    epss=epss, gdelt_doc=gdelt_doc, hackernews=hackernews, feed=feed, dns=dns, ct=ct,
    headers=headers,
)
