"""Revisão de arquivos declarativos do laboratório. Nenhum acesso ao alvo."""

from __future__ import annotations

import re

from .policy import MAX_RELATIONS, Invalid, decode_json, finding

_CSP = "Content-Security-Policy"
_HSTS = "Strict-Transport-Security"
_CTO = "X-Content-Type-Options"
_REFERRER = "Referrer-Policy"
_ALLOWED = {name.lower(): name for name in (_CSP, _HSTS, _CTO, _REFERRER)}
_PACKAGE_ID = re.compile(r"(?:@[a-z0-9][a-z0-9._-]{0,39}/)?[a-z0-9][a-z0-9._-]{0,78}")
_RELEASE = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", re.ASCII)


def _local_csp(value: str) -> bool:
    directives = [part.strip().split() for part in value.split(";") if part.strip()]
    defaults = [parts[1:] for parts in directives if parts[0].lower() == "default-src"]
    return defaults in ([["'self'"]], [["'none'"]])


def _positive_hsts(value: str) -> bool:
    directives = [d.strip().lower() for d in value.split(";") if d.strip()]
    ages = [d for d in directives if d.split("=", 1)[0].strip() == "max-age"]
    if len(ages) != 1:
        return False
    match = re.fullmatch(r"max-age\s*=\s*([0-9]{1,12})", ages[0])
    return bool(match and int(match[1]) > 0)


def _headers(doc: dict) -> dict:
    if set(doc) != {"transport", "headers"} or doc["transport"] != "https" or not isinstance(doc["headers"], dict):
        raise Invalid('Use headers.json com "transport" igual a "https" e um objeto "headers".')
    headers = {}
    for raw, value in doc["headers"].items():
        key = _ALLOWED.get(raw.lower())
        if not key or key in headers or not isinstance(value, str) or not re.fullmatch(r"[ -~]{0,1024}", value):
            raise Invalid("Cabeçalho repetido, inválido ou fora do perfil de quatro controles.")
        headers[key] = value.strip()

    # Perfil mínimo, propositalmente estreito. Passar uma verificação não comprova
    # o comportamento de um navegador ou a configuração efetiva do servidor.
    checks = (
        (_CSP, _local_csp, "Uma regra default-src usa apenas 'self' ou 'none'.",
         "Defina uma base restrita para default-src e revise as diretivas específicas em separado."),
        (_HSTS, _positive_hsts, "Uma diretiva max-age declara prazo positivo.",
         "Confirme o suporte integral a HTTPS antes de escolher um prazo positivo para HSTS."),
        (_CTO, lambda x: x.lower() == "nosniff", "O arquivo declara nosniff.",
         "Declare nosniff e revise o tipo de conteúdo dos recursos."),
        (_REFERRER, lambda x: x.lower() in {"no-referrer", "same-origin", "strict-origin", "strict-origin-when-cross-origin"},
         "A política declarada reduz dados enviados entre origens.",
         "Escolha uma política explícita, por exemplo no-referrer, e teste a navegação."),
    )
    findings, relations = [], []
    passed = 0
    for key, conformant, success, recommendation in checks:
        present = key in headers
        ok = present and conformant(headers[key])
        passed += int(ok)
        result = "conforme ao perfil" if ok else "revisar" if present else "ausente"
        status = "O valor não atende ao perfil local." if present else "O campo não consta da amostra."
        findings.append(finding(
            f"{key} · {result}",
            success if ok else f"{status} {recommendation}",
            f"$.headers.{key}" if present else "$.headers",
            severity="info" if ok else "medium" if key in (_CSP, _HSTS) else "low",
        ))
        if present:
            relations.append({"subject": "headers.json", "predicate": "declara", "object": key})
    return {
        "tool": "headers",
        "summary": (f"{passed} de {len(checks)} controles atendem ao perfil declarado. "
                    "A verificação considera somente a amostra HTTPS local. "
                    "A validade completa das políticas e a entrega em produção requerem revisão."),
        "findings": findings,
        "relations": relations,
    }


def _dependencies(doc: dict) -> dict:
    sections = ("dependencies", "devDependencies", "optionalDependencies")
    if not any(k in doc for k in sections):
        raise Invalid("Use um package.json de laboratório com declarações de dependências diretas.")
    findings = []
    names = {}
    count, pinned = 0, 0
    for section in sections:
        if section not in doc:
            continue
        mapping = doc[section]
        if not isinstance(mapping, dict) or len(mapping) > 500:
            raise Invalid("Use objetos com até 500 dependências por grupo.")
        count += len(mapping)
        review = []
        for key, value in mapping.items():
            if (len(key) > 80 or not _PACKAGE_ID.fullmatch(key) or not isinstance(value, str)
                    or not 1 <= len(value.strip()) <= 256):
                raise Invalid("Nome ou versão de dependência incompatível com o perfil npm local.")
            names[key] = None
            if _RELEASE.fullmatch(value):
                pinned += 1
            else:
                review.append(key)
        review.sort()
        detail = f"{len(mapping) - len(review)} de {len(mapping)} entradas usam versão numérica exata."
        if review:
            sample = ", ".join(review[:3])
            detail += f" Revise faixas e origens no arquivo de bloqueio, começando por {sample}."
        findings.append(finding(
            f"{section} · {len(review)} para revisar", detail, f"$.{section}",
            severity="low" if review else "info",
        ))
    scripts = doc.get("scripts", {})
    if (not isinstance(scripts, dict) or any(not isinstance(v, str) for v in scripts.values())
            or type(doc.get("private", False)) is not bool):
        raise Invalid("Revise os campos private e scripts do package.json.")
    lifecycle = sorted(set(scripts) & {"preinstall", "install", "postinstall", "prepare"})
    findings.append(finding(
        "Rotinas de ciclo de vida",
        "Revise estas rotinas antes de instalar o projeto localmente. " + ", ".join(lifecycle)
        if lifecycle else "O manifesto não declara preinstall, install, postinstall ou prepare.",
        "$.scripts" if "scripts" in doc else "$", severity="low" if lifecycle else "info",
    ))
    private = doc.get("private") is True
    findings.append(finding(
        "Intenção de publicação",
        "O campo private está ativo." if private else
        "O campo private não está ativo. Para projetos internos, avalie habilitá-lo para prevenir publicação acidental.",
        "$.private" if "private" in doc else "$",
    ))
    return {
        "tool": "dependencies",
        "summary": (f"{count} declarações diretas, {pinned} com versão numérica exata. "
                    "O perfil compara o manifesto. Não lê lockfiles, consulta CVEs, baixa ou executa pacotes."),
        "findings": findings,
        "relations": [
            {"subject": "package.json", "predicate": "declara", "object": key}
            for key in sorted(names)[:MAX_RELATIONS]
        ],
    }


def review(name: str, text: str) -> dict:
    filename = name.lower()
    if filename not in ("headers.json", "package.json"):
        raise Invalid("O laboratório aceita somente headers.json ou package.json.")
    data = decode_json(text)
    if not isinstance(data, dict):
        raise Invalid("A análise requer um objeto JSON.")
    return _headers(data) if filename == "headers.json" else _dependencies(data)
