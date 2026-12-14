from __future__ import annotations
import hashlib
import json
from typing import Literal
from pydantic import Field
from academic_report.models import StrictModel, Identifier, Metadata, Options, Preset


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class Chunk(StrictModel):
    id: Identifier
    source_id: Identifier
    locator: str
    text: str = Field(max_length=100000)


class Material(StrictModel):
    id: Identifier
    filename: str
    sha256: str
    size: int
    kind: Literal["pdf", "docx", "text", "python", "image"]
    chunks: list[Chunk]
    code: str | None = None
    asset_path: str | None = None
    warnings: list[str] = Field(default_factory=list)


class OutlineSection(StrictModel):
    id: Identifier
    role: Literal["introduction", "theory", "methodology", "practicum", "results_discussion", "conclusion"]
    title: str = Field(min_length=1, max_length=200)
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=200)


class Outline(StrictModel):
    topic: str = Field(min_length=1, max_length=300)
    questions: list[str] = Field(max_length=100)
    sections: list[OutlineSection] = Field(min_length=1, max_length=12)
    missing_information: list[str] = Field(max_length=100)


class DraftParagraph(StrictModel):
    text: str = Field(min_length=1, max_length=10000)
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=100)
    source_ids: list[Identifier] = Field(max_length=100)
    verification_note: str = Field(max_length=2000)


class SectionDraft(StrictModel):
    paragraphs: list[DraftParagraph] = Field(min_length=1, max_length=40)


class ProjectInput(StrictModel):
    metadata: Metadata
    options: Options = Field(default_factory=Options)
    preset: Preset = Field(default_factory=Preset)


class Approval(StrictModel):
    outline_revision: int = Field(ge=1)
    outline_hash: str


class RunRequest(Approval):
    allow_external_llm: bool = False


class PipelineError(RuntimeError):
    pass


class Conflict(PipelineError):
    pass
