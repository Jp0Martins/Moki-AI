import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from pydantic import model_validator

from .capabilities.policy import reject_credentials

# Entradas de interface nunca são comandos. Evitar segredos conhecidos também no chat.
SECRET = re.compile(
    r"(?i)(?:\bsk-[\w-]{18,}|-----BEGIN [\w ]*PRIVATE KEY|\b(?:ghp_|github_pat_|AKIA)[\w-]{12,}|\bBearer\s+[\w.+/=-]{12,}|(?:password|senha|api[_-]?key|access[_-]?token)\s*['\"]?\s*[:=]\s*['\"]?[^\s]{5,})"
)


def safe(s):
    reject_credentials(s)
    if SECRET.search(s) or any(ord(c) < 32 and c not in "\t\r\n" for c in s):
        raise ValueError("Remova credenciais e caracteres de controle.")
    s.encode("utf8")
    return s


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    @field_validator("*", mode="before")
    @classmethod
    def clean(cls, v):
        return safe(v) if isinstance(v, str) else v


def string(size):
    return Annotated[str, StringConstraints(min_length=1, max_length=size)]


class Login(Input):
    token: string(128)


class Switch(Input):
    enabled: bool


class Project(Input):
    name: string(80)
    goal: string(1000)
    instructions: str = Field(default="", max_length=3000)


class Edit(Input):
    name: string(80) | None = None
    goal: string(1000) | None = None
    instructions: str | None = Field(default=None, max_length=3000)
    archived: bool | None = None


class Note(Input):
    content: string(1500)


class Evidence(Input):
    title: string(160)
    detail: string(3000)
    classification: Literal["fact", "claim", "inference", "hypothesis"]
    source: string(500)
    confidence: Literal["low", "medium", "high"]
    severity: Literal["info", "low", "medium", "high"]
    document_id: string(40) | None = None


class Relation(Input):
    subject: string(100)
    predicate: string(100)
    object: string(100)


class Conversation(Input):
    title: string(100)


class Preview(Input):
    content: string(3000)
    conversation_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")] | None = None


class Chat(Input):
    content: string(3000)
    model: Literal["openai", "local"]
    approved: bool = False
    fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None

    web_operation_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")] | None = (
        None
    )
    web_numbers: list[Annotated[int, Field(ge=1, le=22)]] = Field(
        default_factory=list, max_length=2
    )

    @model_validator(mode="after")
    def local_excerpt(self):
        if self.web_operation_id is None and not self.web_numbers:
            return self
        if (
            self.model != "local"
            or not self.web_operation_id
            or not self.web_numbers
            or len(set(self.web_numbers)) != len(self.web_numbers)
            or self.approved
            or self.fingerprint
        ):
            raise ValueError("Escolha um ou dois recortes para a IA local.")
        return self


class Operation(Input):
    goal: string(500)
    kind: Literal["security", "research"]
    criteria: string(500)
    document_ids: list[Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]] = Field(
        min_length=1, max_length=8
    )
    authorized: bool = False
    synthesize: bool = False
    review: bool = False


class Report(Input):
    title: string(160)


RecordId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]
SourceId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,29}$")]


class WebRequest(Input):
    question: str = Field(min_length=3, max_length=500)
    project_id: RecordId | None = None
    conversation_id: RecordId | None = None
    terms: str = Field(default="", max_length=100)
    providers: list[SourceId] | None = Field(default=None, max_length=4)
    urls: list[string(500)] = Field(default_factory=list, max_length=2)
    synthesize: bool | None = None


class WebStart(WebRequest):
    providers: list[SourceId] = Field(max_length=4)
    synthesize: bool
    fingerprint: str = Field(pattern=r"^[0-9]{10}\.[a-f0-9]{32}\.[a-f0-9]{64}$")
    approved: bool


class WebNote(Input):
    verdict: Literal["pending", "supports", "disputes", "unclear"]
    note: str = Field(default="", max_length=600)


TargetType = Literal["organization", "event", "technology", "own_asset"]
Short = Annotated[str, StringConstraints(min_length=2, max_length=80)]
Line = Annotated[str, StringConstraints(min_length=6, max_length=240)]


class MissionRequest(Input):
    target: Short
    target_type: TargetType
    objective: str = Field(min_length=10, max_length=600)
    project_id: RecordId | None = None
    qid: Annotated[str, StringConstraints(pattern=r"^Q[1-9][0-9]{0,9}$")] | None = None
    aliases: list[Short] = Field(default_factory=list, max_length=4)
    domains: list[Annotated[str, StringConstraints(min_length=4, max_length=253)]] = Field(
        default_factory=list, max_length=5
    )
    products: list[Short] = Field(default_factory=list, max_length=6)
    cves: list[Annotated[str, StringConstraints(pattern=r"^CVE-(?:19|20)\d{2}-\d{4,7}$")]] = Field(
        default_factory=list, max_length=20
    )
    feeds: list[string(500)] = Field(default_factory=list, max_length=4)
    requirements: list[Line] = Field(default_factory=list, max_length=8)
    hypotheses: list[Line] = Field(default_factory=list, max_length=5)
    sources: list[SourceId] | None = Field(default=None, max_length=24)
    cadence_hours: Literal[0, 1, 6, 12, 24, 72, 168] = 24
    max_rounds: int = Field(default=3, ge=1, le=30)
    deadline_days: int = Field(default=14, ge=1, le=90)
    stop_when_answered: bool = False
    synthesize: bool | None = None

    @field_validator("aliases", "domains", "products", "cves", "feeds", "requirements", "hypotheses")
    @classmethod
    def items(cls, values):
        for value in values:
            safe(value)
        if len({v.casefold() for v in values}) != len(values):
            raise ValueError("Itens repetidos.")
        return values


class MissionStart(MissionRequest):
    sources: list[SourceId] = Field(max_length=24)
    synthesize: bool
    fingerprint: str = Field(pattern=r"^[0-9]{10}\.[a-f0-9]{32}\.[a-f0-9]{64}$")
    approved: bool


class MissionRating(Input):
    item: int = Field(ge=1, le=6000)
    hypothesis: int = Field(ge=0, le=4)
    rating: Literal["C", "I", "N", ""]


class Asset(Input):
    domain: Annotated[str, StringConstraints(min_length=4, max_length=253)]


class ArchiveItem(Input):
    kind: Literal["link", "text", "document", "image"]
    title: string(200)
    url: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=4000)
    item: int | None = Field(default=None, ge=1, le=6000)
