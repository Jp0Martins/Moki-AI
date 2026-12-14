"""Análise de inteligência sobre itens coletados. Funções puras, determinísticas e testáveis.

Nenhum texto externo é tratado como instrução. Pessoas não são extraídas como entidades. Os graus
seguem o padrão do Almirantado (confiabilidade da fonte A–F e credibilidade da informação 1–6) e
os julgamentos usam linguagem estimativa. Tudo é sinalização para revisão humana.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from ..capabilities.research import _fold
from . import sources

WEIGHT = dict(A=1.0, B=0.8, C=0.6, D=0.4, E=0.2, F=0.2)
CREDIBILITY = {
    1: "confirmada por fontes independentes",
    2: "provavelmente verdadeira",
    3: "possivelmente verdadeira",
    4: "duvidosa",
    5: "improvável",
    6: "não avaliável",
}
FAMILIES = dict(
    wikidata="wikimedia", wikipedia="wikimedia", rdap="registro", wayback="arquivo",
    arquivo="arquivo", kev="cisa", nvd="nist", epss="first", hackernews="comunidade",
    crossref="bibliografia", openalex="bibliografia", europepmc="bibliografia",
    camara="governo", ibge="governo", bcb="governo", ipea="governo", dns="ativo",
    ct="ativo", headers="ativo",
)
NEWS = {"gdelt_doc", "gdelt", "feed", "hackernews"}
_SINGLE = {"fundação", "sede", "país", "dissolução"}
_DATED = {"fundação", "dissolução", "registro do domínio", "expiração do domínio",
          "primeira captura arquivada", "início", "término", "data", "data de publicação"}
_STOP = set("""
a o os as um uma de da do das dos em no na nos nas para por com sem sobre ao aos e ou que se
the of in on for to and or with by from at as is are was were be has have had its it this that
new news report says said after over into more than how why what who will can could not no
""".split())
_ORG = re.compile(
    r"\b((?:[A-Z][\w&'.-]*\s){0,3}[A-Z][\w&'.-]*\s"
    r"(?:Inc\.?|Corp\.?|Corporation|Ltd\.?|LLC|S\.A\.|Ltda\.?|GmbH|AG|PLC|Group|Grupo|Agency|"
    r"Agência|Ministério|Ministry|Institute|Instituto|University|Universidade|Foundation|Fundação|"
    r"Bank|Banco|Association|Associação|Council|Conselho|Authority|Autoridade|Department|"
    r"Commission|Comissão|Labs?|Networks|Technologies|Systems|Software|Security))\b"
)
_ACRONYM = re.compile(r"\b([A-Z]{3,6})\b")
_ACRONYM_SKIP = set("""
CVE CVSS HTTP HTTPS API SSL TLS VPN RSS USD EUR BRL CEO CTO CFO CISO COO PDF HTML JSON XML URL
DNS IPS IDS SSO MFA SQL XSS RCE CSRF SSH FTP SMB NTLM LDAP AWS GCP NEW THE AND FOR WITH NOT ALL
EPSS NVD KEV UTC GMT ISO IOS LTS TCP UDP CPU GPU RAM SSD WAN LAN SMS OTP UPDATE ALERT BREAKING
""".split())
_NEGATION = re.compile(
    r"\b(?:not|no evidence|denied|denies|false|refuted|debunked|unconfirmed|hoax|n[aã]o|nega\w*|"
    r"desment\w*|falso|falsa|sem evid[eê]ncias?|sem (?:explora\w*|confirma\w*|ind[ií]cios?)|"
    r"without|never|unexploited|boato|refuta\w*)\b"
)
_TEXT_FACTS = (
    ("fundação", re.compile(
        r"\b(?:founded|established|incorporated)\b[^.]{0,80}?\b((?:18|19|20)\d\d)\b")),
    ("fundação", re.compile(
        r"\b(?:fundad[ao]|criad[ao]|estabelecid[ao])\b[^.]{0,80}?\b((?:18|19|20)\d\d)\b")),
    ("sede", re.compile(r"\bheadquartered in ([A-Z][A-Za-z .'-]{1,40}?)(?:,|\.|\s+and\b|\s+with\b)")),
    ("sede", re.compile(
        r"\b(?:sede|sediad[ao])\s+(?:em|no|na)\s+([A-ZÀ-Ú][\wÀ-ú .'-]{1,40}?)(?:,|\.|\s+e\b|\s+com\b)")),
)


def grade(provider, host="", official=()):
    if provider in sources.SOURCES:
        letter = sources.SOURCES[provider]["grade"]
    else:
        letter = sources.LEGACY.get(provider, ("F",))[0]
    if provider == "feed" and host and sources.registrable(host) in {sources.registrable(o) for o in official}:
        return "B"
    return letter


def family(item):
    if item["provider"] in NEWS:
        host = item.get("data", {}).get("host") or item.get("host", "")
        return "imprensa:" + sources.registrable(host) if host else "imprensa"
    return FAMILIES.get(item["provider"], item["provider"])


def _words(value):
    return {w for w in re.findall(r"[a-z0-9]+", _fold(value)) if len(w) > 2 and w not in _STOP}


# Raízes comuns em português para termos frequentes em fontes em inglês. Reduz a barreira de idioma
# entre perguntas e hipóteses do proprietário (pt) e catálogos e manchetes (en). Não é tradução.
_LEXICON = {
    "exploited": "explorada", "exploit": "exploracao", "exploits": "exploracao", "exploitation": "exploracao",
    "vulnerability": "vulnerabilidade", "vulnerabilities": "vulnerabilidade", "flaw": "falha", "flaws": "falha",
    "bug": "falha", "product": "produto", "products": "produto", "attack": "ataque", "attacks": "ataque",
    "attackers": "ataque", "patch": "correcao", "patches": "correcao", "fix": "correcao", "fixed": "correcao",
    "update": "atualizacao", "updates": "atualizacao", "advisory": "aviso", "advisories": "aviso",
    "bulletin": "boletim", "breach": "vazamento", "leak": "vazamento", "leaked": "vazamento",
    "acquisition": "aquisicao", "acquires": "aquisicao", "acquired": "aquisicao", "lawsuit": "processo",
    "outage": "interrupcao", "campaign": "campanha", "campaigns": "campanha", "multiple": "varios",
    "several": "varios", "various": "varios", "known": "conhecido", "headquarters": "sede",
    "headquartered": "sede", "founded": "fundacao", "phishing": "phishing", "impersonation": "imitacao",
    "fake": "falso", "spoofed": "falso", "remote": "remoto", "authentication": "autenticacao", "bypass": "desvio",
}


def _stems(value):
    """Palavras significativas reduzidas a até seis letras, com raízes do léxico pt/en."""
    out = set()
    for word in _words(value):
        word = _LEXICON.get(word, word)
        out.add(word[:6] if word.isalpha() and len(word) > 6 else word)
    return out


def _jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def _year(value):
    match = re.search(r"\b(1[89]\d\d|20\d\d)\b", value or "")
    return match[1] if match else ""


def _same(key, a, b):
    if key in _DATED:
        return _year(a) == _year(b) and bool(_year(a))
    fa, fb = _fold(a).strip(" ."), _fold(b).strip(" .")
    return fa == fb or (len(fa) > 3 and len(fb) > 3 and (fa in fb or fb in fa))


def credibility(items, contradicted=False, majority=True):
    families = {family(i) for i in items}
    best = min((i["grade"] for i in items), default="F")
    if contradicted:
        return 2 if majority and len(families) >= 2 else 4 if not majority else 3
    if len(families) >= 2:
        return 1
    return {"A": 2, "B": 2, "C": 3, "D": 4, "E": 4}.get(best, 6)


def likelihood(cred, best):
    """Linguagem estimativa (ICD 203 adaptada) e nível de confiança analítica."""
    if cred == 1:
        return ("quase certo", "alta") if best in "AB" else ("muito provável", "moderada")
    if cred == 2:
        return ("muito provável", "moderada") if best == "A" else ("provável", "moderada")
    if cred == 3:
        return ("chance equilibrada", "baixa")
    if cred in (4, 5):
        return ("improvável", "baixa")
    return ("não avaliável", "baixa")


def text_facts(item):
    if item["provider"] not in ("wikipedia", "feed", "arquivo", "ipea"):
        return []
    found = []
    for key, pattern in _TEXT_FACTS:
        match = pattern.search(item["text"])
        if match and not any(k == key for k, _ in found):
            value = match[1].strip(" .,")
            if 1 < len(value) <= 60:
                found.append((key, value))
    return found


def profile(items):
    """Fatos consolidados por chave, com valores, fontes, grau e credibilidade."""
    grouped = defaultdict(list)
    for item in items:
        for key, value in [*map(tuple, item.get("facts", [])), *text_facts(item)]:
            if item["provider"] in ("kev", "nvd", "epss", "dns", "ct", "headers") or key in ("CVE", "CWE", "CVSS", "estado NVD", "produto", "uso em ransomware", "prazo de correção CISA"):
                continue
            grouped[key].append((value, item))
    out = []
    for key in sorted(grouped):
        values = []
        for value, item in grouped[key]:
            for entry in values:
                if _same(key, entry["value"], value):
                    if item["number"] not in entry["sources"]:
                        entry["sources"].append(item["number"])
                        entry["items"].append(item)
                    break
            else:
                values.append(dict(value=value, sources=[item["number"]], items=[item]))
        contradicted = key in _SINGLE and len(values) > 1
        ranked = sorted(values, key=lambda v: (-len({family(i) for i in v["items"]}),
                                               min(i["grade"] for i in v["items"]), v["sources"][0]))
        for index, entry in enumerate(ranked):
            entry["credibility"] = credibility(entry["items"], contradicted, index == 0)
            entry["grade"] = min(i["grade"] for i in entry["items"])
        if key in _SINGLE or key in _DATED:
            shown = ranked[:3]
        else:
            shown = ranked[:10]
        out.append(dict(
            key=key,
            value=ranked[0]["value"],
            values=[dict(value=v["value"], sources=sorted(v["sources"]), grade=v["grade"],
                         credibility=v["credibility"]) for v in shown],
            contradiction=contradicted,
            grade=ranked[0]["grade"],
            credibility=ranked[0]["credibility"],
            sources=sorted({n for v in shown for n in v["sources"]}),
        ))
    return out


def contradictions(facts):
    return [dict(key=f["key"], values=f["values"]) for f in facts if f["contradiction"]]


def _entity_id(kind, label):
    return kind + ":" + _fold(label).strip()


def entities(mission, items, facts):
    """Organizações, lugares, produtos, vulnerabilidades e domínios. Nunca pessoas."""
    target = mission["target"]
    nodes = {}
    edges = Counter()
    evidence = defaultdict(set)

    def node(kind, label, number=None):
        label = " ".join(label.split())[:80]
        if len(label) < 2:
            return None
        key = _entity_id(kind, label)
        if key not in nodes:
            nodes[key] = dict(id=key, label=label, type=kind, count=0, sources=set())
        if number is not None:
            nodes[key]["sources"].add(number)
            nodes[key]["count"] += 1
        return key

    root = node("alvo", target)
    nodes[root]["type"] = "alvo"
    by_key = {f["key"]: f for f in facts}
    relation = {"sede": ("lugar", "sede em"), "país": ("lugar", "país"), "setor": ("tema", "setor"),
                "área de atuação": ("tema", "atua em"), "organização-mãe": ("organização", "controlada por"),
                "subsidiária": ("organização", "controla"), "bolsa de valores": ("organização", "listada em"),
                "produto": ("produto", "produz"), "registrador": ("organização", "registrador"),
                "local": ("lugar", "local"), "causa": ("tema", "causa"), "efeito": ("tema", "efeito"),
                "parte de": ("tema", "parte de")}
    for key, (kind, label) in relation.items():
        fact = by_key.get(key)
        if not fact:
            continue
        for value in fact["values"]:
            other = node(kind, value["value"])
            for n in value["sources"]:
                nodes[other]["sources"].add(n)
            nodes[other]["count"] += len(value["sources"])
            edges[(root, other, label)] += len(value["sources"])
            evidence[(root, other, label)].update(value["sources"])
    for item in items:
        data = item.get("data", {})
        if item["provider"] == "kev" and data.get("cve"):
            vendor = node("organização", data.get("vendor") or target, item["number"])
            product = node("produto", data.get("product") or "produto", item["number"])
            edges[(vendor, product, "produz")] += 1
            evidence[(vendor, product, "produz")].add(item["number"])
    severe = sorted(
        (i for i in items if i.get("data", {}).get("cve")),
        key=lambda i: (-(i["data"].get("ransomware") is True), -(i["data"].get("cvss") or 0), i["number"]),
    )[:20]
    for item in severe:
        data = item["data"]
        cve = node("vulnerabilidade", data["cve"], item["number"])
        product = data.get("product")
        parent = node("produto", product) if product else root
        edges[(parent, cve, "afetado por")] += 1
        evidence[(parent, cve, "afetado por")].add(item["number"])
    for item in items:
        if item["provider"] == "rdap":
            domain = node("domínio", item["data"].get("domain", ""), item["number"])
            edges[(root, domain, "domínio")] += 1
            evidence[(root, domain, "domínio")].add(item["number"])
            for ns in item["data"].get("nameservers", [])[:6]:
                provider = sources.registrable(ns)
                if provider != item["data"].get("domain"):
                    other = node("infraestrutura", provider, item["number"])
                    edges[(domain, other, "DNS hospedado em")] += 1
                    evidence[(domain, other, "DNS hospedado em")].add(item["number"])
    texts = [i for i in items if i["provider"] in NEWS | {"wikipedia", "arquivo", "crossref", "openalex", "europepmc", "camara", "ibge", "ipea"}]
    acronyms = Counter()
    for item in texts:
        for match in _ACRONYM.findall(item["title"] + " " + item["text"]):
            if match not in _ACRONYM_SKIP and _fold(match) != _fold(target):
                acronyms[match] += 1
    for item in texts:
        found = set()
        body = item["title"] + ". " + item["text"]
        for match in _ORG.findall(body):
            label = match.strip()
            if _fold(label) != _fold(target) and len(label) <= 80:
                found.add(node("organização", label, item["number"]))
        for match in set(_ACRONYM.findall(body)):
            if acronyms[match] >= 2 and match not in _ACRONYM_SKIP and _fold(match) != _fold(target):
                found.add(node("organização", match, item["number"]))
        for key in found:
            if key:
                edges[(root, key, "mencionado com")] += 1
                evidence[(root, key, "mencionado com")].add(item["number"])
        ordered = sorted(k for k in found if k)
        for a in range(len(ordered)):
            for b in range(a + 1, len(ordered)):
                edges[(ordered[a], ordered[b], "coocorrência")] += 1
                evidence[(ordered[a], ordered[b], "coocorrência")].add(item["number"])
    ranked_nodes = sorted(nodes.values(), key=lambda n: (n["type"] != "alvo", -n["count"], n["label"]))[:70]
    keep = {n["id"] for n in ranked_nodes}
    ranked_edges = sorted(
        ((k, w) for k, w in edges.items() if k[0] in keep and k[1] in keep and k[0] != k[1]),
        key=lambda kw: (-kw[1], kw[0]),
    )[:120]
    return (
        [dict(n, sources=sorted(n["sources"])[:30]) for n in ranked_nodes],
        [dict(source=a, target=b, label=label, weight=w, sources=sorted(evidence[(a, b, label)])[:20])
         for (a, b, label), w in ranked_edges],
    )


def timeline(items, facts):
    events = []
    labels = {"fundação": "Fundação", "dissolução": "Dissolução", "registro do domínio": "Registro do domínio",
              "primeira captura arquivada": "Primeira captura arquivada do site", "início": "Início",
              "término": "Término", "data": "Data do acontecimento", "data de publicação": "Publicação"}
    for fact in facts:
        if fact["key"] in labels:
            for value in fact["values"][:2]:
                events.append(dict(date=value["value"], label=f"{labels[fact['key']]}: {value['value']}",
                                   sources=value["sources"], kind="perfil"))
    for item in items:
        data = item.get("data", {})
        if item["provider"] == "kev" and data.get("cve") and item["published"]:
            events.append(dict(date=item["published"], label=f"{data['cve']} incluída no KEV"
                               + (" · uso em ransomware" if data.get("ransomware") else ""),
                               sources=[item["number"]], kind="vulnerabilidade"))
        elif item["provider"] == "nvd" and data.get("cve") and (data.get("cvss") or 0) >= 9 and item["published"]:
            events.append(dict(date=item["published"], label=f"{data['cve']} publicada com CVSS {data['cvss']:.1f}",
                               sources=[item["number"]], kind="vulnerabilidade"))
        elif item["provider"] in ("gdelt_doc", "gdelt", "feed", "arquivo", "camara", "ibge") and item["published"] and item["kind"] != "tendência de cobertura":
            events.append(dict(date=item["published"], label=item["title"][:160], sources=[item["number"]],
                               kind="comunicado" if item["provider"] == "feed" else "notícia"))
        elif item["provider"] == "hackernews" and item["published"] and data.get("points", 0) >= 100:
            events.append(dict(date=item["published"], label=item["title"][:160], sources=[item["number"]],
                               kind="discussão"))
    for spike in coverage(items)["spikes"]:
        events.append(dict(date=spike["date"], label=f"Pico de cobertura: {spike['value']} artigos",
                           sources=spike["sources"], kind="cobertura"))
    events.sort(key=lambda e: (e["date"], e["label"]), reverse=True)
    return events[:90]


def coverage(items):
    series, tone, sources_ = [], None, []
    for item in items:
        if item["provider"] == "gdelt_doc" and item["kind"] == "tendência de cobertura":
            series = item["data"].get("series", [])
            tone = item["data"].get("tone")
            sources_ = [item["number"]]
    values = [v for _, v, _ in series]
    spikes = []
    if len(values) >= 14:
        mean = statistics.fmean(values)
        spread = statistics.pstdev(values)
        median = statistics.median(values)
        for day, value, _ in series:
            if spread and value > mean + 3 * spread and value > 2 * max(median, 1):
                spikes.append(dict(date=day, value=value, sources=sources_))
    providers = Counter(i["provider"] for i in items)
    hosts = {sources.registrable(i["host"]) for i in items if i.get("host")}
    return dict(items=len(items), providers=dict(sorted(providers.items())), hosts=len(hosts),
                series=series, tone=tone, spikes=spikes[:5], total=sum(values))


def claims(mission, items):
    """Agrupa manchetes e comunicados semelhantes. Reprodução não conta como confirmação."""
    target = _words(mission["target"])
    pool = [i for i in items if i["provider"] in NEWS | {"arquivo", "camara", "ibge"} and i["kind"] != "tendência de cobertura"]
    groups = []
    for item in sorted(pool, key=lambda i: i["number"]):
        words = _words(item["title"]) - target
        if len(words) < 2:
            continue
        for group in groups:
            if _jaccard(words, group["words"]) >= 0.45:
                group["items"].append(item)
                group["words"] |= words
                break
        else:
            groups.append(dict(words=set(words), items=[item]))
    out = []
    for group in groups:
        members = group["items"]
        hosts = {family(i) for i in members}
        titles = [_words(i["title"]) for i in members]
        echoed = len(hosts) >= 2 and all(_jaccard(titles[0], t) >= 0.85 for t in titles[1:])
        cred = credibility(members) if not echoed else min(credibility(members[:1]) + 0, 6)
        out.append(dict(
            text=members[0]["title"],
            sources=sorted(i["number"] for i in members),
            independent=1 if echoed else len(hosts),
            echoed=echoed,
            first=min((i["published"] for i in members if i["published"]), default=""),
            last=max((i["published"] for i in members if i["published"]), default=""),
            credibility=cred,
            grade=min(i["grade"] for i in members),
        ))
    out.sort(key=lambda c: (-c["independent"], -len(c["sources"]), c["sources"][0]))
    return out[:40]


def exposure(items):
    kev = [i for i in items if i["provider"] == "kev" and i.get("data", {}).get("cve")]
    nvd = [i for i in items if i["provider"] == "nvd" and i.get("data", {}).get("cve")]
    scores = {}
    for item in items:
        if item["provider"] == "epss":
            scores.update(item["data"].get("scores", {}))
    summary_kev = next((i for i in items if i["provider"] == "kev" and i["kind"] == "catálogo KEV"), None)
    summary_nvd = [i for i in items if i["provider"] == "nvd" and i["kind"] == "síntese NVD"]
    recent = (date.today() - timedelta(days=90)).isoformat()
    rows = {}
    for item in kev + nvd:
        data = item["data"]
        row = rows.setdefault(data["cve"], dict(cve=data["cve"], kev=False, ransomware=False, cvss=None,
                                                severity="", product="", added="", published="",
                                                due="", sources=[]))
        row["sources"].append(item["number"])
        if item["provider"] == "kev":
            row.update(kev=True, ransomware=bool(data.get("ransomware")), product=data.get("product", ""),
                       added=data.get("added", ""), due=data.get("due", ""))
        else:
            row.update(cvss=data.get("cvss"), severity=data.get("severity", ""), published=item["published"])
        if data["cve"] in scores:
            row["epss"] = scores[data["cve"]]["epss"]
            row["percentile"] = scores[data["cve"]]["percentile"]
    table = sorted(rows.values(), key=lambda r: (not r["kev"], not r["ransomware"], -(r.get("epss") or 0),
                                                 -(r["cvss"] or 0), r["cve"]))
    return dict(
        rows=table[:60],
        kev=len([r for r in table if r["kev"]]),
        ransomware=len([r for r in table if r["ransomware"]]),
        kev_recent=len([r for r in table if r["kev"] and r["added"] >= recent]),
        critical=len([r for r in table if (r["cvss"] or 0) >= 9]),
        epss_high=len([r for r in table if (r.get("epss") or 0) >= 0.5]),
        catalog=summary_kev["data"] if summary_kev else None,
        catalog_source=summary_kev["number"] if summary_kev else None,
        nvd=[dict(term=i["data"].get("term"), total=i["data"].get("total"), recent=i["data"].get("recent"),
                  source=i["number"]) for i in summary_nvd],
    )


def _own_findings(items, today):
    out = []
    for item in items:
        data = item.get("data", {})
        n = [item["number"]]
        if item["provider"] == "dns":
            spf, dmarc = data.get("spf", []), data.get("dmarc", [])
            if not spf:
                out.append(("high", f"{data['domain']} não publica SPF. Terceiros podem enviar e-mails em nome do domínio com mais facilidade.", n))
            elif re.search(r"[+?]all\b", spf[0]):
                out.append(("high", f"O SPF de {data['domain']} termina de forma permissiva ({spf[0][-12:]}).", n))
            elif "~all" in spf[0]:
                out.append(("low", f"O SPF de {data['domain']} usa ~all (falha branda). Avalie -all após revisar remetentes.", n))
            if not dmarc:
                out.append(("high", f"{data['domain']} não publica DMARC. Falsificação de remetente não é bloqueada pelos destinatários.", n))
            elif re.search(r"\bp=none\b", dmarc[0].replace(" ", "")):
                out.append(("medium", f"O DMARC de {data['domain']} está em monitoramento (p=none), sem bloquear falsificações.", n))
            if not data.get("caa"):
                out.append(("low", f"{data['domain']} não restringe autoridades certificadoras por CAA.", n))
        elif item["provider"] == "rdap":
            expiry = data.get("events", {}).get("expiration", "")
            if expiry:
                left = (date.fromisoformat(expiry) - today).days
                if left < 60:
                    out.append(("high", f"O registro de {data['domain']} expira em {left} dias ({expiry}).", n))
                elif left < 180:
                    out.append(("medium", f"O registro de {data['domain']} expira em {left} dias ({expiry}).", n))
            if data.get("dnssec") is False:
                out.append(("low", f"{data['domain']} não usa DNSSEC.", n))
        elif item["provider"] == "ct":
            wild = [h for h in data.get("hostnames", []) if h.startswith("*.")]
            out.append(("info", f"{len(data.get('hostnames', []))} nomes aparecem em certificados públicos de {data['domain']}"
                        + (f", incluindo {len(wild)} curingas" if wild else "") + ". Confira se todos são esperados.", n))
            if data.get("expiring"):
                out.append(("medium", f"{len(data['expiring'])} certificados públicos de {data['domain']} expiram em até 14 dias.", n))
        elif item["provider"] == "headers":
            final = (data.get("hops") or [{}])[-1]
            present = set(final.get("headers", {}))
            if final.get("status") and final["status"] >= 400:
                out.append(("info", f"A página inicial de {final.get('host')} respondeu {final['status']}.", n))
            else:
                missing = [h for h in ("strict-transport-security", "content-security-policy", "x-content-type-options")
                           if h not in present]
                if missing:
                    out.append(("medium" if "strict-transport-security" in missing else "low",
                                f"A página inicial de {final.get('host')} não envia: {', '.join(missing)}.", n))
            for leak in ("server", "x-powered-by"):
                value = final.get("headers", {}).get(leak, "")
                if re.search(r"\d", value):
                    out.append(("low", f"O cabeçalho {leak} revela versão de software ({value[:60]}).", n))
    return out


def indicators(mission, items, facts, groups, cover, exposure_, history):
    """Indicadores de contrainteligência: engano, desinformação, imitação e exposição."""
    out = []

    def add(kind, severity, text, numbers):
        out.append(dict(type=kind, severity=severity, text=text, sources=sorted(set(numbers))[:20]))

    for group in groups:
        if group["echoed"]:
            add("reprodução", "medium",
                f"{len(group['sources'])} fontes repetem quase o mesmo texto ({group['text'][:90]}). Tratadas como uma só origem.",
                group["sources"])
    for fact in facts:
        if fact["contradiction"]:
            values = "; ".join(f"{v['value']} [{', '.join(map(str, v['sources']))}]" for v in fact["values"])
            add("contradição", "medium", f"As fontes divergem sobre {fact['key']}: {values}.", fact["sources"])
    single = [f for f in facts if f["key"] in _SINGLE and not f["contradiction"] and f["credibility"] > 1]
    if single:
        add("fonte única", "low", "Sem confirmação independente: " + ", ".join(f["key"] for f in single)
            + ". Wikidata e Wikipedia contam como uma só família de fontes.", [n for f in single for n in f["sources"]])
    today = date.today().isoformat()
    future = [i for i in items if i["published"] and i["published"] > today]
    if future:
        add("anomalia temporal", "low", f"{len(future)} itens trazem data futura. Verifique erro de índice ou publicação agendada.",
            [i["number"] for i in future])
    founded = next((f for f in facts if f["key"] == "fundação"), None)
    if founded and _year(founded["value"]):
        early = [i for i in items if i["provider"] in NEWS and i["published"] and i["published"][:4] < _year(founded["value"])]
        if early:
            add("anomalia temporal", "medium", f"{len(early)} publicações são anteriores à fundação informada ({founded['value']}).",
                [i["number"] for i in early])
    for spike in cover["spikes"]:
        add("pico de cobertura", "info",
            f"Pico de {spike['value']} artigos em {spike['date']}, acima de três desvios da média. Verifique se há fato real ou campanha coordenada.",
            spike["sources"])
    if cover["tone"] is not None and cover["tone"] <= -3:
        add("tom", "info", f"O tom médio da cobertura é negativo ({cover['tone']}). Considere viés de seleção dos veículos.",
            [n for s in cover["spikes"] for n in s["sources"]])
    official = {sources.registrable(d) for d in mission.get("domains", [])}
    brand = [w for w in re.findall(r"[a-z0-9]+", _fold(mission["target"])) if len(w) >= 4]
    lookalike = defaultdict(list)
    for item in items:
        host = item.get("data", {}).get("host") or item.get("host", "")
        if not host:
            continue
        base = sources.registrable(host)
        if official and base not in official and any(b in base.split(".")[0] for b in brand):
            lookalike[base].append(item["number"])
    for base, numbers in sorted(lookalike.items()):
        add("possível imitação", "high",
            f"O domínio {base} usa a marca, mas não consta entre os domínios oficiais declarados. Confirme a titularidade antes de confiar no conteúdo.",
            numbers)
    hostile = [i for i in items if any("instruções" in f.lower() for f in i.get("flags", [])) or i.get("data", {}).get("suspicious")]
    if hostile:
        add("instruções embutidas", "high",
            f"{len(hostile)} itens contêm texto que tenta instruir sistemas automatizados. Isolados da síntese.",
            [i["number"] for i in hostile])
    weak = [i for i in items if i["grade"] in "DEF"]
    if items and len(weak) / len(items) > 0.5:
        add("baixa confiabilidade", "medium",
            f"{len(weak)} de {len(items)} itens vêm de fontes de grau D a F. As conclusões dependem de confirmação.",
            [i["number"] for i in weak][:20])
    changed = [i for i in items if i.get("previous")]
    if changed:
        add("conteúdo alterado", "medium", f"{len(changed)} itens mudaram desde a rodada anterior. Compare as versões.",
            [i["number"] for i in changed])
    if exposure_["ransomware"]:
        add("exploração ativa", "high",
            f"{exposure_['ransomware']} vulnerabilidades do KEV têm uso conhecido em ransomware.",
            [n for r in exposure_["rows"] if r["ransomware"] for n in r["sources"]])
    if exposure_["kev_recent"]:
        add("exploração ativa", "high",
            f"{exposure_['kev_recent']} vulnerabilidades foram incluídas no KEV nos últimos 90 dias.",
            [n for r in exposure_["rows"] if r["kev"] and r["added"] >= (date.today() - timedelta(days=90)).isoformat() for n in r["sources"]])
    if exposure_["epss_high"]:
        add("probabilidade de exploração", "medium",
            f"{exposure_['epss_high']} CVEs têm EPSS igual ou acima de 50%.",
            [n for r in exposure_["rows"] if (r.get("epss") or 0) >= 0.5 for n in r["sources"]])
    if mission["target_type"] == sources.OWN:
        for severity, text, numbers in _own_findings(items, date.today()):
            add("exposição do ativo", severity, text, numbers)
    order = dict(high=0, medium=1, low=2, info=3)
    out.sort(key=lambda i: (order[i["severity"]], i["type"], i["text"]))
    return out[:60]


REQUIREMENTS = {
    sources.ORG: [
        ("perfil", "Identidade e perfil institucional: sede, fundação, setor e controle societário."),
        ("presenca", "Presença digital declarada: domínios oficiais, registro e histórico de arquivo."),
        ("exposicao", "Exposição a vulnerabilidades exploradas e risco de exploração dos produtos."),
        ("cobertura", "Acontecimentos e cobertura recentes nos últimos três meses."),
        ("contrainteligencia", "Indícios de engano, inconsistência entre fontes ou imitação da marca."),
    ],
    sources.EVENT: [
        ("fato", "O que aconteceu, segundo fontes de referência e corroboração independente."),
        ("cronologia", "Quando: cronologia dos marcos com datas confirmadas."),
        ("envolvidos", "Organizações e instituições envolvidas."),
        ("narrativas", "Narrativas concorrentes, divergências e sinais de desinformação."),
        ("cobertura", "Tendência e tom da cobertura."),
    ],
    sources.TECH: [
        ("perfil", "Desenvolvedor, natureza e situação da tecnologia."),
        ("kev", "Vulnerabilidades com exploração confirmada (KEV)."),
        ("recentes", "Vulnerabilidades recentes e severidade (NVD)."),
        ("epss", "Probabilidade de exploração das vulnerabilidades coletadas (EPSS)."),
        ("avisos", "Avisos oficiais e discussão técnica."),
    ],
    sources.OWN: [
        ("controle", "Controle do ativo comprovado pelo proprietário."),
        ("registro", "Registro, expiração e DNSSEC do domínio."),
        ("email", "Proteção contra falsificação de e-mail (SPF e DMARC)."),
        ("superficie", "Certificados públicos e cabeçalhos de segurança."),
        ("mencoes", "Menções públicas e possíveis imitações da marca."),
    ],
}


def _status(ok, partial=False):
    return "answered" if ok else "partial" if partial else "gap"


def requirements(mission, items, facts, groups, exposure_, cover, found_indicators, ents):
    by = defaultdict(list)
    for item in items:
        by[item["provider"]].append(item)
    keys = {f["key"]: f for f in facts}
    news = [i for i in items if i["provider"] in NEWS and i["kind"] not in ("tendência de cobertura",)]
    news_hosts = {family(i) for i in news}
    results = []

    def add(rid, text, status, answer, numbers, gap="", cred=None):
        best = min((i["grade"] for i in items if i["number"] in numbers), default="F")
        cred = cred or (credibility([i for i in items if i["number"] in numbers]) if numbers else 6)
        word, confidence = likelihood(cred, best) if status != "gap" else ("não avaliável", "baixa")
        results.append(dict(id=rid, text=text, status=status, answer=answer, sources=sorted(set(numbers))[:25],
                            likelihood=word, confidence=confidence, gap=gap))

    for rid, text in REQUIREMENTS[mission["target_type"]]:
        if rid == "perfil":
            parts = [k for k in ("sede", "fundação", "setor", "instância de", "país", "organização-mãe") if k in keys]
            answer = "; ".join(f"{k}: {keys[k]['value']}" for k in parts[:5])
            numbers = [n for k in parts for n in keys[k]["sources"]]
            cred = min((keys[k]["credibility"] for k in parts), default=6)
            add(rid, text, _status(len(parts) >= 3, bool(parts)), answer or "Sem fatos de perfil.", numbers,
                "" if len(parts) >= 3 else "Confirmar perfil com fonte oficial do próprio alvo.", cred)
        elif rid == "presenca":
            rd, wb = by["rdap"], by["wayback"]
            answer = "; ".join(
                [f"{i['data']['domain']} registrado em {i['data']['events'].get('registration', '?')}" for i in rd]
                + [f"arquivo desde {i['data'].get('first') or '?'}" for i in wb])
            add(rid, text, _status(bool(rd) and bool(wb), bool(rd or wb)),
                answer or "Nenhum domínio oficial declarado ou consultado.", [i["number"] for i in rd + wb],
                "" if rd and wb else "Declarar o domínio oficial para RDAP e Wayback.")
        elif rid in ("exposicao", "kev"):
            catalog = exposure_["catalog"]
            if catalog is None:
                add(rid, text, "gap", "Catálogo KEV não consultado.", [], "Incluir CISA KEV nas fontes.")
            else:
                answer = (f"{catalog['matched']} entradas no KEV ({exposure_['ransomware']} com uso em ransomware, "
                          f"{exposure_['kev_recent']} nos últimos 90 dias)")
                if rid == "exposicao" and exposure_["nvd"]:
                    answer += "; " + "; ".join(f"NVD: {n['total']} CVEs no histórico e {n['recent']} recentes para {n['term']}" for n in exposure_["nvd"])
                if exposure_["epss_high"]:
                    answer += f"; {exposure_['epss_high']} com EPSS ≥ 50%"
                numbers = [exposure_["catalog_source"]] + [n["source"] for n in exposure_["nvd"]]
                add(rid, text, "answered", answer + ".", numbers, cred=2)
        elif rid == "recentes":
            nv = exposure_["nvd"]
            add(rid, text, _status(bool(nv)), "; ".join(f"{n['recent']} CVEs nos últimos 120 dias e {n['total']} no histórico para {n['term']}" for n in nv) or "NVD não consultada.",
                [n["source"] for n in nv], "" if nv else "Incluir NVD nas fontes.", cred=2)
        elif rid == "epss":
            scored = [r for r in exposure_["rows"] if r.get("epss") is not None]
            add(rid, text, _status(bool(scored)), f"{len(scored)} CVEs com EPSS; {exposure_['epss_high']} acima de 50%." if scored else "Sem pontuações EPSS.",
                [n for i in by["epss"] for n in [i["number"]]], "" if scored else "Coletar CVEs (KEV ou NVD) e EPSS.", cred=2)
        elif rid in ("cobertura",):
            series = cover["series"]
            answer = f"{len(news)} itens de {len(news_hosts)} origens"
            if series:
                answer += f"; {cover['total']} artigos indexados pelo GDELT em 3 meses"
            if cover["spikes"]:
                answer += "; picos em " + ", ".join(s["date"] for s in cover["spikes"])
            numbers = [i["number"] for i in news][:20] + [n for s in cover["spikes"] for n in s["sources"]]
            add(rid, text, _status(len(news) >= 3 and len(news_hosts) >= 2, bool(news) or bool(series)), answer + ".",
                numbers, "" if len(news_hosts) >= 2 else "Ampliar a cobertura (GDELT limitado ou poucas origens).")
        elif rid in ("contrainteligencia", "narrativas"):
            relevant = [i for i in found_indicators if i["type"] not in ("exploração ativa", "probabilidade de exploração", "exposição do ativo")]
            answer = (f"{len(relevant)} indicadores: " + "; ".join(i["type"] for i in relevant[:6])) if relevant else "Nenhum indicador de engano ou imitação nas fontes coletadas."
            if rid == "narrativas":
                answer += f" {len(groups)} grupos de alegações; {sum(1 for g in groups if g['independent'] >= 2)} com duas ou mais origens."
            add(rid, text, "answered" if items else "gap", answer, [n for i in relevant for n in i["sources"]][:25] or [i["number"] for i in items[:3]])
        elif rid == "fato":
            ref = by["wikipedia"] + by["wikidata"]
            strong = [g for g in groups if g["independent"] >= 2]
            numbers = [i["number"] for i in ref] + [n for g in strong[:3] for n in g["sources"]]
            answer = (ref[0]["text"][:400] if ref else "") + (" " + "; ".join(g["text"] for g in strong[:3]) if strong else "")
            add(rid, text, _status(bool(ref) and bool(strong), bool(ref or strong)), answer.strip() or "Sem fonte de referência.", numbers,
                "" if ref and strong else "Buscar confirmação independente do acontecimento.")
        elif rid == "cronologia":
            dated = [i for i in items if i["published"]]
            add(rid, text, _status(len(dated) >= 3, bool(dated)), f"{len(dated)} itens datados entre {min((i['published'] for i in dated), default='?')} e {max((i['published'] for i in dated), default='?')}.",
                [i["number"] for i in dated][:20])
        elif rid == "envolvidos":
            orgs = [n for n in ents[0] if n["type"] == "organização"]
            add(rid, text, _status(len(orgs) >= 2, bool(orgs)), ", ".join(n["label"] for n in orgs[:10]) or "Nenhuma organização extraída.",
                [s for n in orgs[:10] for s in n["sources"]][:25])
        elif rid == "avisos":
            feeds = by["feed"] + by["hackernews"]
            add(rid, text, _status(bool(by["feed"]), bool(feeds)), f"{len(by['feed'])} avisos oficiais e {len(by['hackernews'])} discussões técnicas.",
                [i["number"] for i in feeds][:20], "" if by["feed"] else "Indicar o feed oficial de avisos do fabricante.")
        elif rid == "controle":
            verified = mission.get("verified", [])
            add(rid, text, _status(bool(verified)), ("Controle provado por TXT para " + ", ".join(verified)) if verified else "Sem prova de controle.", [], cred=1 if verified else 6)
            results[-1]["likelihood"], results[-1]["confidence"] = ("quase certo", "alta") if verified else ("não avaliável", "baixa")
        elif rid == "registro":
            rd = by["rdap"]
            add(rid, text, _status(bool(rd)), "; ".join(f"{i['data']['domain']}: expira em {i['data']['events'].get('expiration', '?')}, DNSSEC {'ativo' if i['data'].get('dnssec') else 'inativo'}" for i in rd) or "RDAP não consultado.",
                [i["number"] for i in rd])
        elif rid == "email":
            ds = by["dns"]
            answer = "; ".join(f"{i['data']['domain']}: SPF {'presente' if i['data']['spf'] else 'ausente'}, DMARC {'presente' if i['data']['dmarc'] else 'ausente'}" for i in ds)
            add(rid, text, _status(bool(ds)), answer or "DNS não consultado.", [i["number"] for i in ds])
        elif rid == "superficie":
            parts = by["ct"] + by["headers"]
            add(rid, text, _status(bool(by["ct"]) and bool(by["headers"]), bool(parts)),
                "; ".join(i["text"][:160] for i in parts) or "CT e cabeçalhos não consultados.", [i["number"] for i in parts])
        elif rid == "mencoes":
            imitations = [i for i in found_indicators if i["type"] == "possível imitação"]
            add(rid, text, _status(bool(news), False), f"{len(news)} menções públicas; {len(imitations)} possíveis imitações.",
                [i["number"] for i in news][:15] + [n for i in imitations for n in i["sources"]])
    target = _stems(mission["target"])
    for index, custom in enumerate(mission.get("requirements", [])):
        stems = _stems(custom) - target
        topic = next((name for name, roots in _TOPICS if stems & roots), None)
        rid = f"pir{index + 1}"
        if topic == "exposicao" and exposure_["catalog"] is not None or topic == "exposicao" and exposure_["rows"]:
            rows_ = [r for r in exposure_["rows"] if r["ransomware"]] if "ransom" in stems else exposure_["rows"]
            if "recent" in stems or "ultimo" in stems:
                cutoff = (date.today() - timedelta(days=90)).isoformat()
                rows_ = [r for r in rows_ if (r["added"] or r["published"]) >= cutoff]
            numbers = ([exposure_["catalog_source"]] if exposure_["catalog_source"] else []) + [n for r in rows_[:12] for n in r["sources"]]
            answer = (f"{len(rows_)} CVEs: " + ", ".join(f"{r['cve']} ({r['product'] or 'produto não informado'}"
                      + (f", EPSS {r['epss'] * 100:.0f}%" if r.get("epss") is not None else "") + ")" for r in rows_[:8])
                      + ("…" if len(rows_) > 8 else "") + ".") if rows_ else "Nenhuma CVE correspondente nas fontes coletadas."
            add(rid, custom, "answered" if rows_ else "partial", answer, numbers,
                "" if rows_ else "Confirmar nomes de produto e fabricante no KEV e na NVD.", cred=2 if rows_ else None)
        elif topic == "avisos" and by["feed"]:
            recent = sorted(by["feed"], key=lambda i: i["published"], reverse=True)
            answer = (f"{len(recent)} avisos no feed oficial; mais recentes: "
                      + "; ".join(f"{i['published'] or 'sem data'} · {i['title'][:100]}" for i in recent[:3]) + ".")
            official = any(i["grade"] in "AB" for i in recent)
            add(rid, custom, "answered" if official else "partial", answer, [i["number"] for i in recent[:10]],
                "" if official else "O feed não está no domínio oficial declarado.", cred=2 if official else None)
        elif topic == "perfil" and facts:
            wanted = [f for f in facts if _stems(f["key"]) & stems] or [f for f in facts if f["key"] in ("sede", "fundação", "país", "setor")]
            add(rid, custom, _status(any(f["credibility"] <= 2 for f in wanted), bool(wanted)),
                "; ".join(f"{f['key']}: {f['value']}" + (" (divergente)" if f["contradiction"] else "") for f in wanted[:5]) or "Sem fatos de perfil.",
                [n for f in wanted for n in f["sources"]], "" if any(f["credibility"] <= 2 for f in wanted) else "Confirmar com fonte oficial do alvo.",
                min((f["credibility"] for f in wanted), default=6))
        elif topic == "contrainteligencia":
            relevant = [i for i in found_indicators if i["type"] not in ("exploração ativa", "probabilidade de exploração")]
            add(rid, custom, "answered" if items else "gap",
                ("; ".join(f"{i['type']}: {i['text']}" for i in relevant[:4])) or "Nenhum indicador de engano ou imitação nas fontes coletadas.",
                [n for i in relevant for n in i["sources"]][:20] or [i["number"] for i in items[:3]])
        elif topic == "cobertura" and (news or cover["series"]):
            add(rid, custom, _status(len(news_hosts) >= 2, True),
                f"{len(news)} itens de {len(news_hosts)} origens" + (f"; {cover['total']} artigos no GDELT em 3 meses" if cover["series"] else "")
                + ("; picos em " + ", ".join(x["date"] for x in cover["spikes"]) if cover["spikes"] else "") + ".",
                [i["number"] for i in news][:20], "" if len(news_hosts) >= 2 else "Ampliar a cobertura.")
        else:
            need = max(1, math.ceil(0.5 * len(stems)))
            hits = [i for i in items if stems and len(stems & _stems(i["title"] + " " + i["text"])) >= need]
            hits.sort(key=lambda i: (i["grade"], -len(stems & _stems(i["title"] + " " + i["text"])), i["number"]))
            families = {family(i) for i in hits}
            add(rid, custom, _status(len(families) >= 2 or any(i["grade"] == "A" for i in hits), bool(hits)),
                "; ".join(f"[{i['number']}] {i['title'][:120]}" for i in hits[:4]) or "Nenhum item corresponde aos termos do requisito.",
                [i["number"] for i in hits][:20],
                "" if len(families) >= 2 else "Buscar uma segunda família de fontes para este requisito.")
    return results


_TOPICS = (
    ("contrainteligencia", {"imitac", "imita", "phishi", "fraude", "falsif", "falso", "golpe", "engano", "desinf", "manipu"}),
    ("exposicao", {"vulner", "cve", "kev", "explor", "explorada", "ransom", "ransomware", "epss", "cvss", "falha", "correca"}),
    ("avisos", {"aviso", "avisos", "comuni", "feed", "boletim", "public", "oficia"}),
    ("perfil", {"sede", "fundac", "fundou", "fundada", "pais", "setor", "contro", "subsid", "matriz"}),
    ("cobertura", {"cobert", "notici", "impren", "midia", "reperc", "jornal", "manche"}),
)


def ach(mission, items, ratings):
    """Matriz de hipóteses concorrentes (Heuer). Sugestão automática, ajustável pelo proprietário."""
    hypotheses = mission.get("hypotheses", [])
    if len(hypotheses) < 2:
        return None
    target = _stems(mission["target"])
    terms = [(_stems(h) - target) or _stems(h) for h in hypotheses]
    # Polaridade da hipótese: "não houve exploração" contradiz evidência afirmativa e vice-versa.
    polarity = [bool(_NEGATION.search(_fold(h))) for h in hypotheses]
    # Termos comuns a todas as hipóteses definem o escopo da pergunta; os demais as distinguem.
    # Quando as hipóteses diferem pela negação ("houve" e "não houve"), a polaridade é o discriminador.
    shared = set.intersection(*terms)
    polar = len(set(polarity)) > 1
    if shared and (polar or all(t - shared for t in terms)):
        terms = [t - shared for t in terms]
    else:
        shared = set()

    def body_of(i):
        return i["title"] + " " + i["kind"] + " " + i["text"]

    candidates = [i for i in items if i["kind"] not in ("tendência de cobertura", "catálogo KEV", "síntese NVD")
                  and shared <= _stems(body_of(i))]
    relevance = {i["number"]: max(len(t & _stems(body_of(i))) for t in terms) + (len(shared) if polar else 0)
                 for i in candidates}
    pool = sorted(candidates, key=lambda i: (-relevance[i["number"]], i["grade"], i["number"]))
    per_provider = Counter()
    rows = []
    for item in pool:
        if not relevance[item["number"]]:
            break
        if per_provider[item["provider"]] >= 15:
            continue
        body = _fold(body_of(item))
        words = _stems(body_of(item))
        cells = []
        for index, wanted in enumerate(terms):
            manual = ratings.get((item["number"], index))
            if manual:
                cells.append(dict(rating=manual, origin="proprietário"))
                continue
            overlap = len(wanted & words)
            anchor = wanted if overlap else shared if polar else set()
            if not anchor:
                cells.append(dict(rating="N", origin="automática"))
                continue
            sentences = [x for x in re.split(r"[.!?]\s", body) if anchor & _stems(x)]
            negated = any(_NEGATION.search(x) for x in sentences)
            opposed = negated != polarity[index]
            strong = overlap >= max(1, math.ceil(0.5 * len(wanted))) if wanted else False
            if strong or polar:
                cells.append(dict(rating="I" if opposed else "C", origin="automática"))
            else:
                cells.append(dict(rating="N", origin="automática"))
        if any(c["rating"] != "N" for c in cells):
            per_provider[item["provider"]] += 1
            rows.append(dict(item=item["number"], title=item["title"][:140], grade=item["grade"], cells=cells,
                             diagnostic=len({c["rating"] for c in cells}) > 1))
        if len(rows) >= 25:
            break
    rows.sort(key=lambda r: (not r["diagnostic"], r["grade"], r["item"]))
    scores = []
    for index, hypothesis in enumerate(hypotheses):
        inconsistency = sum(WEIGHT[r["grade"]] for r in rows if r["cells"][index]["rating"] == "I")
        support = sum(WEIGHT[r["grade"]] for r in rows if r["cells"][index]["rating"] == "C")
        scores.append(dict(hypothesis=hypothesis, inconsistency=round(inconsistency, 2), support=round(support, 2)))
    favored = None
    if rows:
        ordered = sorted(range(len(scores)), key=lambda i: (scores[i]["inconsistency"], -scores[i]["support"]))
        a, b = scores[ordered[0]], scores[ordered[1]]
        if (a["inconsistency"], -a["support"]) != (b["inconsistency"], -b["support"]):
            favored = ordered[0]
    return dict(hypotheses=hypotheses, rows=rows, scores=scores, favored=favored,
                diagnostic=sum(r["diagnostic"] for r in rows))


def judgments(mission, facts, exposure_, groups, cover, found_indicators, reqs, matrix):
    """Ordem de relevância para decisão: exposição, alegações corroboradas, contrainteligência, perfil."""
    out = []
    profile_out = []
    keys = {f["key"]: f for f in facts}
    target = mission["target"]
    for key, phrase in (("sede", "tem sede em"), ("fundação", "foi fundada em"), ("país", "está ligada ao país"),
                        ("organização-mãe", "é controlada por")):
        fact = keys.get(key)
        if fact:
            word, confidence = likelihood(fact["credibility"], fact["grade"])
            note = " As fontes divergem." if fact["contradiction"] else ""
            profile_out.append(dict(text=f"É {word} que {target} {phrase} {fact['value']}.{note}", likelihood=word,
                                    confidence=confidence, sources=fact["sources"][:6]))
    if exposure_["catalog"] is not None and exposure_["kev"]:
        out.append(dict(
            text=(f"É quase certo que ao menos {exposure_['kev']} vulnerabilidades ligadas a {target} já foram exploradas ativamente"
                  + (f", {exposure_['ransomware']} delas em campanhas de ransomware" if exposure_["ransomware"] else "")
                  + (f"; {exposure_['kev_recent']} entraram no catálogo nos últimos 90 dias" if exposure_["kev_recent"] else "") + "."),
            likelihood="quase certo", confidence="alta",
            sources=[exposure_["catalog_source"]] + [n for r in exposure_["rows"][:4] for n in r["sources"]]))
    elif exposure_["catalog"] is not None:
        out.append(dict(text=f"Não há entradas de {target} no catálogo KEV consultado. Isso não exclui exploração não registrada.",
                        likelihood="provável", confidence="moderada", sources=[exposure_["catalog_source"]]))
    if exposure_["epss_high"]:
        out.append(dict(text=f"É provável que {exposure_['epss_high']} CVEs coletados sejam alvo de exploração nos próximos 30 dias, segundo o modelo EPSS.",
                        likelihood="provável", confidence="moderada",
                        sources=[n for r in exposure_["rows"] if (r.get("epss") or 0) >= 0.5 for n in r["sources"]][:6]))
    for group in groups[:3]:
        if group["independent"] >= 2:
            word, confidence = likelihood(group["credibility"], group["grade"])
            out.append(dict(text=f"É {word} que: {group['text']} ({group['independent']} origens independentes).",
                            likelihood=word, confidence=confidence, sources=group["sources"][:6]))
    if cover["spikes"]:
        out.append(dict(text="A cobertura teve picos em " + ", ".join(s["date"] for s in cover["spikes"]) + ". Picos isolados pedem verificação do fato gerador.",
                        likelihood="não avaliável", confidence="baixa", sources=[n for s in cover["spikes"] for n in s["sources"]][:4]))
    high = [i for i in found_indicators if i["severity"] == "high" and i["type"] not in ("exploração ativa",)]
    if high:
        out.append(dict(text="Indicadores críticos de contrainteligência: " + "; ".join(i["text"] for i in high[:3]),
                        likelihood="não avaliável", confidence="moderada", sources=[n for i in high[:3] for n in i["sources"]][:8]))
    if matrix and matrix["favored"] is not None:
        best = matrix["scores"][matrix["favored"]]
        tied = [x for x in matrix["scores"] if x["inconsistency"] == best["inconsistency"]]
        text = (f"Na matriz ACH, a hipótese menos contrariada pelas evidências é: {best['hypothesis']} (inconsistência {best['inconsistency']})."
                if len(tied) == 1 else
                f"A matriz ACH não discrimina as hipóteses: {len(tied)} empatam em inconsistência {best['inconsistency']}. "
                f"A maior consistência aparente ({best['hypothesis']}) não basta para escolher; buscar evidência que contradiga uma delas.")
        out.append(dict(text=text,
                        likelihood="chance equilibrada", confidence="baixa",
                        sources=[r["item"] for r in matrix["rows"] if r["diagnostic"]][:6]))
    return (out + profile_out)[:12]


def gaps(reqs, issues):
    out = [dict(requirement=r["id"], text=r["gap"]) for r in reqs if r["status"] != "answered" and r["gap"]]
    for issue in issues[:8]:
        out.append(dict(requirement="coleta", text=issue))
    return out


def bluf(mission, reqs, found, items):
    answered = sum(r["status"] == "answered" for r in reqs)
    top = [j["text"] for j in found[:2]]
    lead = (f"{len(items)} itens de {len({family(i) for i in items})} famílias de fontes sustentam {answered} de "
            f"{len(reqs)} requisitos de inteligência sobre {mission['target']}.")
    return " ".join([lead, *top])[:1200]


def assess(mission, items, ratings=None, issues=()):
    """Avaliação completa de uma rodada sobre o acervo atual da missão."""
    ratings = ratings or {}
    facts = profile(items)
    cover = coverage(items)
    groups = claims(mission, items)
    exposure_ = exposure(items)
    ents = entities(mission, items, facts)
    found = indicators(mission, items, facts, groups, cover, exposure_, None)
    reqs = requirements(mission, items, facts, groups, exposure_, cover, found, ents)
    matrix = ach(mission, items, ratings)
    keys = judgments(mission, facts, exposure_, groups, cover, found, reqs, matrix)
    return dict(
        profile=facts,
        contradictions=contradictions(facts),
        entities=ents[0],
        edges=ents[1],
        timeline=timeline(items, facts),
        coverage=cover,
        claims=groups,
        exposure=exposure_,
        indicators=found,
        requirements=reqs,
        ach=matrix,
        judgments=keys,
        gaps=gaps(reqs, list(issues)),
        bluf=bluf(mission, reqs, keys, items),
        grades=dict(sorted(Counter(i["grade"] for i in items).items())),
    )
