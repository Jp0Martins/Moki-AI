"""Respostas sintéticas para testes sem rede. Ativo só com MOKI_BLOCK_PUBLIC=1 e MOKI_INTEL_REPLAY=sintetico.

O alvo fictício Aurora Redes exercita contradições, imitação de marca, reprodução de texto,
pico de cobertura, vulnerabilidades exploradas e exposição de um ativo próprio.
"""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from ..open_sources import Hit
from ..public_http import PublicError, Response

DOMAIN = "aurora-redes-ficticia.com"


def enabled():
    return os.environ.get("MOKI_BLOCK_PUBLIC") == "1" and os.environ.get("MOKI_INTEL_REPLAY") == "sintetico"


def _day(offset):
    return (date.today() - timedelta(days=offset)).isoformat()


def _json(url, value, mime="application/json"):
    return Response(url, json.dumps(value).encode(), mime)


def _claim(value, kind="item"):
    if kind == "item":
        data = {"value": {"entity-type": "item", "id": value}, "type": "wikibase-entityid"}
    elif kind == "time":
        data = {"value": {"time": value, "precision": 9}, "type": "time"}
    else:
        data = {"value": value, "type": "string"}
    return {"mainsnak": {"snaktype": "value", "datavalue": data}, "rank": "normal"}


def _wikidata(url, query):
    action = query.get("action", [""])[0]
    if action == "wbsearchentities":
        term = query["search"][0]
        if term.lower().startswith("pessoa"):
            return _json(url, {"search": [{"id": "Q999100", "label": term, "description": "pessoa fictícia",
                                           "match": {"type": "label", "text": term}}]})
        return _json(url, {"search": [
            {"id": "Q999001", "label": term, "description": "empresa fictícia de segurança de redes",
             "match": {"type": "label", "text": term}},
            {"id": "Q999002", "label": term + " (banda)", "description": "grupo musical fictício",
             "match": {"type": "label", "text": term}},
        ]})
    ids = query["ids"][0].split("|")
    if ids == ["Q999100"]:
        return _json(url, {"entities": {"Q999100": {"labels": {"pt": {"value": "Pessoa Teste"}},
                                                    "claims": {"P31": [_claim("Q5")]}}}})
    if ids == ["Q999001"]:
        return _json(url, {"entities": {"Q999001": {
            "labels": {"pt": {"value": "Aurora Redes"}},
            "descriptions": {"pt": {"value": "empresa fictícia de segurança de redes"}},
            "aliases": {"pt": [{"value": "Aurora Redes S.A."}]},
            "sitelinks": {"enwiki": {"title": "Aurora Redes"}, "ptwiki": {"title": "Aurora Redes"}},
            "modified": "2026-11-20T10:00:00Z",
            "claims": {
                "P31": [_claim("Q4830453")], "P17": [_claim("Q155")], "P159": [_claim("Q174")],
                "P571": [_claim("+2009-01-01T00:00:00Z", "time")],
                "P856": [_claim("https://www." + DOMAIN + "/", "string")],
                "P452": [_claim("Q880371")], "P355": [_claim("Q999003")],
            },
        }}})
    names = {"Q4830453": "empresa", "Q155": "Brasil", "Q174": "São Paulo", "Q880371": "segurança de redes",
             "Q999003": "Aurora Labs"}
    return _json(url, {"entities": {q: {"labels": {"pt": {"value": names.get(q, q)}}} for q in ids}})


def _wikipedia(url, query):
    lang = urlsplit(url).hostname.split(".")[0]
    text = {
        "en": ("Aurora Redes is a fictional Brazilian network security company headquartered in Campinas, "
               "with offices in Lisbon. It was founded in 2010 and sells firewalls and VPN gateways. "
               "In 2026 the company disclosed exploited flaws in its AuroraOS firewall."),
        "pt": ("A Aurora Redes é uma empresa fictícia brasileira de segurança de redes, com sede em Campinas. "
               "Foi fundada em 2010 e fabrica firewalls e gateways VPN."),
    }[lang]
    return _json(url, {"query": {"pages": [{
        "title": "Aurora Redes", "extract": text, "touched": "2026-11-30T12:00:00Z",
        "fullurl": f"https://{lang}.wikipedia.org/wiki/Aurora_Redes"}]}})


def _rdap(url):
    domain = url.rsplit("/", 1)[-1]
    expiry = (date.today() + timedelta(days=40)).isoformat()
    return _json(url, {
        "objectClassName": "domain", "ldhName": domain.upper(),
        "status": ["client transfer prohibited"],
        "events": [{"eventAction": "registration", "eventDate": "2008-05-02T10:00:00Z"},
                   {"eventAction": "expiration", "eventDate": expiry + "T10:00:00Z"},
                   {"eventAction": "last changed", "eventDate": _day(20) + "T10:00:00Z"}],
        "nameservers": [{"ldhName": "ns1.provedor-dns-ficticio.net"}, {"ldhName": "ns2.provedor-dns-ficticio.net"}],
        "secureDNS": {"delegationSigned": False},
        "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["version", {}, "text", "4.0"],
                                                                        ["fn", {}, "text", "Registro Fictício Ltda"]]]},
                     {"roles": ["registrant"], "vcardArray": ["vcard", [["fn", {}, "text", "Titular Que Não Deve Aparecer"]]]}],
    }, "application/rdap+json")


def _wayback(url, query):
    stamp = query.get("timestamp", [""])[0]
    ts = "20090314120000" if stamp else _day(3).replace("-", "") + "080000"
    return _json(url, {"archived_snapshots": {"closest": {
        "available": True, "status": "200", "timestamp": ts,
        "url": f"http://web.archive.org/web/{ts}/http://{DOMAIN}/"}}})


def _kev(url):
    rows = [
        {"cveID": "CVE-2026-41001", "vendorProject": "Aurora Redes", "product": "AuroraOS",
         "vulnerabilityName": "Aurora Redes AuroraOS Authentication Bypass", "dateAdded": _day(12),
         "shortDescription": "AuroraOS contains an authentication bypass in the management interface.",
         "requiredAction": "Apply updates.", "dueDate": _day(-9), "knownRansomwareCampaignUse": "Known",
         "notes": "", "cwes": ["CWE-287"]},
        {"cveID": "CVE-2025-30077", "vendorProject": "Aurora Redes", "product": "Aurora VPN Gateway",
         "vulnerabilityName": "Aurora Redes VPN Gateway Path Traversal", "dateAdded": _day(220),
         "shortDescription": "Path traversal allows reading files from the gateway.",
         "requiredAction": "Apply updates.", "dueDate": _day(199), "knownRansomwareCampaignUse": "Unknown",
         "notes": "", "cwes": ["CWE-22"]},
        {"cveID": "CVE-2024-11111", "vendorProject": "Outra Empresa", "product": "Outro Produto",
         "vulnerabilityName": "Unrelated", "dateAdded": _day(400), "shortDescription": "Unrelated entry.",
         "requiredAction": "Apply updates.", "dueDate": _day(380), "knownRansomwareCampaignUse": "Unknown",
         "notes": "", "cwes": []},
    ]
    return _json(url, {"title": "CISA Catalog of Known Exploited Vulnerabilities", "catalogVersion": "2026.12.10",
                       "dateReleased": _day(1) + "T12:00:00Z", "count": len(rows), "vulnerabilities": rows})


def _nvd(url, query):
    if "pubStartDate" not in query:
        return _json(url, {"totalResults": 12, "vulnerabilities": []})

    def cve(cid, score, severity, offset, text):
        return {"cve": {"id": cid, "published": _day(offset) + "T10:00:00.000", "vulnStatus": "Analyzed",
                        "descriptions": [{"lang": "en", "value": text}],
                        "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": score, "baseSeverity": severity}}]},
                        "weaknesses": [{"description": [{"lang": "en", "value": "CWE-287"}]}]}}
    return _json(url, {"totalResults": 3, "vulnerabilities": [
        cve("CVE-2026-41001", 9.8, "CRITICAL", 14, "Authentication bypass in Aurora Redes AuroraOS."),
        cve("CVE-2026-41020", 6.5, "MEDIUM", 30, "Information disclosure in Aurora Redes VPN Gateway."),
        cve("CVE-2026-41055", 7.2, "HIGH", 45, "Command injection in Aurora Redes management API."),
    ]})


def _epss(url, query):
    scores = {"CVE-2026-41001": "0.91", "CVE-2025-30077": "0.42", "CVE-2026-41020": "0.03", "CVE-2026-41055": "0.12"}
    wanted = query["cve"][0].split(",")
    return _json(url, {"status": "OK", "data": [
        {"cve": c, "epss": scores.get(c, "0.01"), "percentile": "0.9", "date": _day(0)} for c in wanted]})


def _gdelt(url, query):
    mode = query["mode"][0]
    if mode == "artlist":
        def art(n, host, title, offset):
            return {"url": f"https://{host}/noticias/aurora-{n}", "title": title,
                    "seendate": _day(offset).replace("-", "") + "T120000Z", "domain": host,
                    "language": "Portuguese", "sourcecountry": "Brazil"}
        return _json(url, {"articles": [
            art(1, "jornal-exemplo.com.br", "Aurora Redes confirma falha explorada em firewalls AuroraOS", 10),
            art(2, "portal-tec-exemplo.com", "Aurora Redes confirma falha explorada em firewalls AuroraOS", 10),
            art(3, "seguranca-exemplo.org", "Agência CISA inclui falha da Aurora Redes no catálogo KEV", 11),
            art(4, "economia-exemplo.com.br", "Aurora Redes anuncia aquisição da Aurora Labs", 40),
            art(5, "aurora-redes-suporte.com", "Aurora Redes suporte: baixe a correção urgente aqui", 9),
            art(6, "mercado-exemplo.com", "Ações da Aurora Redes caem após falha em firewalls", 9),
        ]})
    if mode == "timelinevolraw":
        data = []
        for offset in range(60, -1, -1):
            value = 2 + (offset % 3)
            if offset == 10:
                value = 48
            data.append({"date": _day(offset).replace("-", "") + "T000000Z", "value": value, "norm": 1000})
        return _json(url, {"timeline": [{"series": "Article Count", "data": data}]})
    return _json(url, {"tonechart": [{"bin": -6, "count": 20}, {"bin": -3, "count": 12}, {"bin": 1, "count": 5}]})


def _hn(url):
    return _json(url, {"hits": [
        {"objectID": "4001", "title": "AuroraOS auth bypass exploited in the wild", "url": None,
         "created_at": _day(11) + "T09:00:00Z", "points": 210, "num_comments": 88, "author": "omitido"},
        {"objectID": "4002", "title": "Ask HN: Anyone running Aurora Redes firewalls?", "url": None,
         "created_at": _day(300) + "T09:00:00Z", "points": 12, "num_comments": 9, "author": "omitido"},
    ]})


def _feed(url):
    body = f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Avisos Aurora</title>
<item><title>AuroraOS: correção de desvio de autenticação</title><link>https://www.{DOMAIN}/avisos/aurora-2026-01.html</link>
<pubDate>{date.today().strftime('%a, %d %b %Y')} 10:00:00 GMT</pubDate><description>Atualize o AuroraOS para a versão 7.4.2.</description></item>
<item><title>Gateway VPN: leitura indevida de arquivos</title><link>https://www.{DOMAIN}/avisos/aurora-2025-07.html</link>
<pubDate>Tue, 06 May 2025 10:00:00 GMT</pubDate><description>Correção disponível desde maio.</description></item>
</channel></rss>"""
    return Response(url, body.encode(), "application/rss+xml")


def _dns(url, query):
    name, kind = query["name"][0], query["type"][0]
    answers = {
        ("TXT", False): ["v=spf1 include:_spf.provedor-email-ficticio.net ~all", "moki-verify=" + "0" * 32],
        ("TXT", True): [],
        ("MX", False): ["10 mx1.provedor-email-ficticio.net."],
        ("CAA", False): [],
        ("NS", False): ["ns1.provedor-dns-ficticio.net.", "ns2.provedor-dns-ficticio.net."],
    }.get((kind, name.startswith("_dmarc.")), [])
    return _json(url, {"Status": 0, "Answer": [{"name": name, "type": 16, "data": a} for a in answers]})


def _ct(url):
    expiry = (date.today() + timedelta(days=9)).isoformat() + "T00:00:00Z"
    return _json(url, [
        {"id": "101", "dns_names": [DOMAIN, "www." + DOMAIN], "not_before": _day(80) + "T00:00:00Z", "not_after": expiry},
        {"id": "102", "dns_names": ["vpn." + DOMAIN, "painel-antigo." + DOMAIN], "not_before": _day(30) + "T00:00:00Z",
         "not_after": (date.today() + timedelta(days=60)).isoformat() + "T00:00:00Z"},
    ])


def respond(provider, url, purpose="api"):
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    if provider == "wikidata":
        return _wikidata(url, query)
    if provider == "wikipedia":
        return _wikipedia(url, query)
    if provider == "rdap":
        return _rdap(url)
    if provider == "wayback":
        return _wayback(url, query)
    if provider == "kev":
        return _kev(url)
    if provider == "nvd":
        return _nvd(url, query)
    if provider == "epss":
        return _epss(url, query)
    if provider == "gdelt_doc":
        return _gdelt(url, query)
    if provider == "hackernews":
        return _hn(url)
    if provider == "feed":
        return _feed(url)
    if provider == "dns":
        return _dns(url, query)
    if provider == "ct":
        return _ct(url)
    if provider == "headers":
        host = parts.hostname
        if host == DOMAIN:
            return Response(url, b"", "", headers=(("location", "https://www." + DOMAIN + "/"),), status=301)
        return Response(url, b"", "text/html", headers=(("server", "nginx/1.18.0"), ("x-content-type-options", "nosniff")), status=200)
    raise PublicError("Fonte sem resposta sintética.")


def legacy(provider, terms):
    title = "Firewall vulnerabilities in Latin American vendors: a case study of AuroraOS"
    text = "Estudo fictício sobre falhas em firewalls da Aurora Redes e a resposta do fabricante."
    if provider == "openalex":
        return [Hit(title, "https://openalex.org/W4999000001", text + " DOI 10.5555/aurora.2026.001", _day(90), "metadados")]
    if provider == "crossref":
        return [Hit(title, "https://doi.org/10.5555/aurora.2026.001", text, _day(90), "metadados")]
    return []
