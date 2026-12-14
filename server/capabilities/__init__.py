"""Fronteira tipada de capacidades determinísticas locais."""

from __future__ import annotations

from .baselines import review
from .catalog import CATALOG
from .extractors import extract
from .policy import EXTENSIONS, Invalid, extension, normalize
from .research import research

__all__ = ["CATALOG", "EXTENSIONS", "analyze", "extract"]


def analyze(kind: str, name: str, text: str, goal: str) -> dict:
    """O Core confirma escopo e autorização antes de entregar texto ao processo."""
    ext = extension(name)
    source = normalize(text)
    objective = normalize(goal, 500)
    if kind == "security":
        return review(name, source)
    if kind == "research":
        return research(ext, source, objective)
    raise Invalid("Use uma operação de pesquisa ou de laboratório.")
