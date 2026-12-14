"""Produto de inteligência em Markdown. Todo texto externo é escapado antes de entrar no relatório."""

from __future__ import annotations

import re

from ..db import now
from ..discovery import planner as web_planner
from . import analysis, sources

_LEVEL = dict(high="Alta", medium="Média", low="Baixa", info="Informativa")
_STATUS = dict(answered="Respondido", partial="Parcial", gap="Lacuna")
_TYPES = {sources.ORG: "Organização", sources.EVENT: "Evento ou tema", sources.TECH: "Tecnologia ou produto",
          sources.OWN: "Ativo próprio"}


def q(value):
    return re.sub(r"([\\*_\[\]<>#|`~!])", r"\\\1", " ".join(str(value).split()))


def refs(numbers):
    numbers = sorted(set(n for n in numbers if isinstance(n, int)))[:12]
    return " ".join(f"[{n}]" for n in numbers)


def name(provider):
    meta = sources.SOURCES.get(provider) or web_planner.PROVIDERS.get(provider) or {}
    return meta.get("name", provider)


def markdown(mission, number, assessment, items, notes, brief, alerts, used):
    plan = mission["plan"]
    lines = [
        f"# Produto de inteligência · {q(mission['target'])}",
        "",
        f"Uso do proprietário · {_TYPES[mission['target_type']]} · Missão {mission['id'][:8]} · Rodada {number} · "
        f"Emitido em {now()[:16].replace('T', ' ')} UTC",
        "",
        "**Objetivo.** " + q(plan["objective"]),
        "",
    ]
    if not assessment:
        lines += ["## Situação", "", q(mission["stop_reason"] or "A rodada não produziu avaliação."), ""]
        lines += [f"- {q(n)}" for n in notes]
        return "\n".join(lines)
    lines += ["## Conclusão principal (BLUF)", "", q(assessment["bluf"]), ""]
    if brief:
        lines += ["### Síntese com IA local", "",
                  "Conferida estruturalmente: cada parágrafo cita fontes e os valores constam delas. A semântica exige revisão.", ""]
        for paragraph in brief.split("\n\n"):
            lines += [re.sub(r"\\\[(\d{1,4})\\\]", r"[\1]", q(paragraph)), ""]
    lines += ["## Julgamentos-chave", ""]
    for j in assessment["judgments"]:
        lines.append(f"- {q(j['text'])} *{q(j['likelihood'])}, confiança {q(j['confidence'])}.* {refs(j['sources'])}")
    lines += ["", "## Requisitos de inteligência", "", "| Requisito | Situação | Resposta | Estimativa | Fontes |",
              "| --- | --- | --- | --- | --- |"]
    for r in assessment["requirements"]:
        lines.append(f"| {q(r['text'])} | {_STATUS[r['status']]} | {q(r['answer'])[:400]} | "
                     f"{q(r['likelihood'])} ({q(r['confidence'])}) | {refs(r['sources'])} |")
    if alerts:
        lines += ["", "## Alertas desta rodada", ""]
        for a in alerts[:30]:
            lines.append(f"- **{_LEVEL[a['severity']]}** · {q(a['text'])}" + (f" [{a['item']}]" if a["item"] else ""))
    if assessment["profile"]:
        lines += ["", "## Perfil do alvo", "", "| Atributo | Valor | Grau | Credibilidade | Fontes |",
                  "| --- | --- | --- | --- | --- |"]
        for f in assessment["profile"]:
            values = "; ".join(q(v["value"]) for v in f["values"][:6])
            lines.append(f"| {q(f['key'])} | {values}{' · divergente' if f['contradiction'] else ''} | {f['grade']} | "
                         f"{f['credibility']} · {analysis.CREDIBILITY[f['credibility']]} | {refs(f['sources'])} |")
    exposure = assessment["exposure"]
    if exposure["rows"] or exposure["catalog"]:
        lines += ["", "## Exposição a vulnerabilidades", ""]
        lines.append(f"{exposure['kev']} no KEV, {exposure['ransomware']} com uso em ransomware, "
                     f"{exposure['kev_recent']} incluídas nos últimos 90 dias, {exposure['critical']} com CVSS ≥ 9 e "
                     f"{exposure['epss_high']} com EPSS ≥ 50%.")
        if exposure["rows"]:
            lines += ["", "| CVE | KEV | Ransomware | CVSS | EPSS | Data | Fontes |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for r in exposure["rows"][:20]:
                epss = f"{r['epss'] * 100:.1f}%" if r.get("epss") is not None else "—"
                cvss = f"{r['cvss']:.1f}" if r["cvss"] is not None else "—"
                lines.append(f"| {r['cve']} | {'sim' if r['kev'] else 'não'} | {'conhecido' if r['ransomware'] else '—'} | "
                             f"{cvss} | {epss} | {r['added'] or r['published'] or '—'} | {refs(r['sources'])} |")
    lines += ["", "## Contrainteligência", ""]
    if assessment["indicators"]:
        for i in assessment["indicators"]:
            lines.append(f"- **{_LEVEL[i['severity']]}** · {q(i['type'])} · {q(i['text'])} {refs(i['sources'])}")
    else:
        lines.append("Nenhum indicador de engano, inconsistência ou exposição nas fontes coletadas.")
    if assessment["claims"]:
        lines += ["", "### Alegações e corroboração", "", "| Alegação | Origens independentes | Credibilidade | Fontes |",
                  "| --- | --- | --- | --- |"]
        for c in assessment["claims"][:12]:
            note = " · reprodução" if c["echoed"] else ""
            lines.append(f"| {q(c['text'])[:200]} | {c['independent']}{note} | {c['credibility']} · "
                         f"{analysis.CREDIBILITY[c['credibility']]} | {refs(c['sources'])} |")
    if assessment["timeline"]:
        lines += ["", "## Linha do tempo", ""]
        for e in assessment["timeline"][:35]:
            lines.append(f"- **{q(e['date'])}** · {q(e['label'])} {refs(e['sources'])}")
    if assessment["entities"]:
        lines += ["", "## Entidades e relações", "",
                  "Organizações, lugares, produtos, domínios e vulnerabilidades. Pessoas não são extraídas.", ""]
        names = {n["id"]: n["label"] for n in assessment["entities"]}
        for n in assessment["entities"][:25]:
            lines.append(f"- {q(n['label'])} · {q(n['type'])} · {n['count']} menções {refs(n['sources'][:6])}")
        if assessment["edges"]:
            lines += ["", "Relações mais fortes:", ""]
            for e in assessment["edges"][:20]:
                lines.append(f"- {q(names.get(e['source'], e['source']))} → {q(e['label'])} → "
                             f"{q(names.get(e['target'], e['target']))} ({e['weight']}) {refs(e['sources'][:4])}")
    matrix = assessment.get("ach")
    if matrix:
        lines += ["", "## Hipóteses concorrentes (ACH)", ""]
        for index, score in enumerate(matrix["scores"]):
            mark = " · menos contrariada" if matrix["favored"] == index else ""
            lines.append(f"- H{index + 1}: {q(score['hypothesis'])} · inconsistência {score['inconsistency']} · "
                         f"apoio {score['support']}{mark}")
        lines += ["", "| Evidência | " + " | ".join(f"H{i + 1}" for i in range(len(matrix["hypotheses"]))) + " |",
                  "| --- | " + " | ".join("---" for _ in matrix["hypotheses"]) + " |"]
        for row in matrix["rows"][:20]:
            cells = " | ".join(c["rating"] + ("*" if c["origin"] == "proprietário" else "") for c in row["cells"])
            lines.append(f"| [{row['item']}] {q(row['title'])[:100]} ({row['grade']}) | {cells} |")
        lines += ["", "C consistente, I inconsistente, N neutra. Asterisco indica avaliação do proprietário; as demais são sugestões automáticas."]
    lines += ["", "## Lacunas e próximos passos de coleta", ""]
    if assessment["gaps"]:
        lines += [f"- {q(g['text'])}" for g in assessment["gaps"]]
    else:
        lines.append("Sem lacunas registradas pelos critérios automáticos.")
    lines += [
        "", "## Metodologia e limites", "",
        "- Confiabilidade da fonte na escala do Almirantado (A a F) e credibilidade da informação de 1 a 6.",
        "- Fontes da mesma família (por exemplo, Wikidata e Wikipedia, ou o mesmo veículo) não contam como confirmação independente.",
        "- Linguagem estimativa: quase certo, muito provável, provável, chance equilibrada, improvável.",
        "- Pessoas não são alvo nem entidade do grafo. Contatos são minimizados na coleta.",
        f"- {used} consultas públicas nesta rodada, dentro do teto autorizado de {mission['max_requests']} para a missão.",
        "- Hashes comprovam integridade do texto armazenado, não autoria ou veracidade. Revisão humana necessária.",
        "", "## Fontes", "",
    ]
    for item in items:
        version = f" · versão nova de [{item['previous']}]" if item.get("previous") else ""
        lines.append(f"- [{item['number']}] **{q(item['title'])[:180]}** · {item['grade']} · {q(name(item['provider']))} · "
                     f"{q(item['kind'])} · publicação {q(item['published'] or 'sem data')} · coleta {item['created_at'][:10]}"
                     f"{version} · {q(item['url'])} · SHA-256 {item['sha256'][:16]}…")
    return "\n".join(lines)
