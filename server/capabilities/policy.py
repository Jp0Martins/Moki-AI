"""Política do processamento de fontes locais. Sem leitura de caminhos ou URLs."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from typing import Any

EXTENSIONS = [
    ".txt", ".md", ".json", ".csv", ".html", ".htm",
    ".rss", ".xml", ".atom", ".docx", ".pdf",
]
MAX_BYTES = 4 * 1024 * 1024
MAX_CHARS = 100_000
MAX_FINDINGS = 12
MAX_RELATIONS = 15

# Bloqueia algumas credenciais reconhecíveis antes da indexação. Não substitui a
# revisão dos originais. Jamais reproduza o valor, o caminho ou a exceção nativa.
_SECRET = re.compile(
    r"-----BEGIN [A-Z0-9 ]{0,24}PRIVATE KEY-----"
    r"|\b(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\w-]{16,}"
    r"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"
    r"|\bBearer[ \t]+\S{8,}"
    r"|(?:^|[\s,{\"'])"
    r"(?:[a-z0-9]{1,20}[_-])?(?:api[_-]?key|private[_-]?key|password|senha|"
    r"secret|token|authorization|cookie|set-cookie)"
    r"[\"']?\s{0,12}[:=]\s{0,12}[\"']?[^\s\"',}]+"
    r"|https?://[^/\s:@]{1,160}:[^/\s@]{1,160}@",
    re.IGNORECASE | re.MULTILINE,
)
_HIDDEN = re.compile(r"[\u061c\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")


class Invalid(ValueError):
    """Erro com mensagem fixa apta a ser exibida no cliente."""


def reject_credentials(value: str) -> None:
    if _SECRET.search(_HIDDEN.sub("", unicodedata.normalize("NFKC", value))):
        raise Invalid("Possível credencial no conteúdo. Remova os dados sensíveis antes de importar.")


def extension(name: str) -> str:
    if (not isinstance(name, str) or not 1 <= len(name) <= 180 or name != name.strip()
            or name.startswith(".") or any(c in name for c in ("/", "\\", ":", "\t", "\r", "\n"))
            or _CONTROL.search(name) or _HIDDEN.search(name)):
        raise Invalid("Use um nome de arquivo simples, sem caminhos ou caracteres de controle.")
    reject_credentials(name)
    ext = "." + name.rsplit(".", 1)[-1].lower()
    if "." not in name or ext not in EXTENSIONS:
        raise Invalid("Formato de arquivo não aceito.")
    return ext


def normalize(value: str, limit: int = MAX_CHARS) -> str:
    if not isinstance(value, str) or not value:
        raise Invalid("Texto vazio ou inválido.")
    if len(value) > limit:
        raise Invalid("Texto acima do limite permitido. Divida o material em partes menores.")
    if _CONTROL.search(value):
        raise Invalid("O conteúdo contém bytes ou caracteres de controle não aceitos.")
    text = unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    text = _HIDDEN.sub("", text)
    if len(text) > limit:
        raise Invalid("Texto normalizado acima do limite permitido.")
    if not text.strip():
        raise Invalid("Nenhum texto legível foi encontrado.")
    reject_credentials(text)
    return text


def _object(pairs: list[tuple[str, Any]]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Invalid("JSON ambíguo. Remova chaves repetidas.")
    return obj


def decode_json(text: str) -> Any:
    """Sem chaves repetidas, constantes não finitas ou credenciais escapadas."""
    try:
        value = json.loads(text, object_pairs_hook=_object)
    except Invalid:
        raise
    except (RecursionError, ValueError):
        raise Invalid("JSON inválido ou complexo demais.") from None
    stack = [(value, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > 40:
            raise Invalid("JSON com mais de 40 níveis.")
        if isinstance(node, float) and not math.isfinite(node):
            raise Invalid("Número JSON não finito.")
        if isinstance(node, str) and (_CONTROL.search(node) or _HIDDEN.search(node)):
            raise Invalid("JSON contém caracteres ocultos ou de controle.")
        if isinstance(node, list):
            stack.extend((x, depth + 1) for x in node)
        elif isinstance(node, dict):
            stack.extend((x, depth + 1) for pair in node.items() for x in pair)
    reject_credentials(json.dumps(value, ensure_ascii=False))
    return value


def short(text: str, length: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= length else text[:length-1].rstrip() + "…"


def finding(title: str, detail: str, source: str, *, classification: str = "fact",
            severity: str = "info", confidence: str = "high") -> dict[str, str]:
    return {
        "title": short(title, 90),
        "detail": short(detail, 420),
        "source": short(source, 120),
        "classification": classification,
        "severity": severity,
        "confidence": confidence,
    }
