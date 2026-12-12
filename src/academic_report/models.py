from __future__ import annotations

from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


Identifier = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=100000)]


class Metadata(StrictModel):
    report_type: Literal["practicum", "assignment", "paper", "project"] = "practicum"
    course: Text
    title: Text
    author_name: Text
    student_id: Text
    lecturer: Text
    study_program: Text
    faculty: Text
    university: Text
    year: int = Field(ge=1900, le=2200)
    logo_asset_id: Identifier | None = None


class Options(StrictModel):
    language: Literal["id", "en"] = "id"
    citation_style: Literal["APA", "IEEE"] = "APA"
    length: Literal["brief", "standard", "complete"] = "standard"
    split_mode: Literal["single", "intro_practicum"] = "single"
    screenshot_placeholders: bool = True
    include_source_code: bool = False


class TextInline(StrictModel):
    type: Literal["text"] = "text"
    text: str
    bold: bool = False
    italic: bool = False


class CitationInline(StrictModel):
    type: Literal["citation"] = "citation"
    source_ids: list[Identifier] = Field(min_length=1)


class CrossReference(StrictModel):
    type: Literal["cross_reference"] = "cross_reference"
    target_id: Identifier


Inline = Annotated[TextInline | CitationInline | CrossReference, Field(discriminator="type")]


class BlockBase(StrictModel):
    id: Identifier
    evidence_refs: list[Identifier] = Field(default_factory=list)


class Paragraph(BlockBase):
    type: Literal["paragraph"] = "paragraph"
    inlines: list[Inline] = Field(min_length=1)


class ListBlock(BlockBase):
    type: Literal["list"] = "list"
    ordered: bool = False
    items: list[Text] = Field(min_length=1)


class CodeBlock(BlockBase):
    type: Literal["code"] = "code"
    language: Literal["python", "text"] = "python"
    filename: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,100}$")
    code: Text

    @model_validator(mode="after")
    def safe_filename(self):
        suffix = ".py" if self.language == "python" else ".txt"
        if not self.filename.lower().endswith(suffix):
            raise ValueError(f"Kode {self.language} harus memakai ekstensi {suffix}")
        return self


class ExecutionOutput(BlockBase):
    type: Literal["execution_output"] = "execution_output"
    execution_id: Identifier


class Figure(BlockBase):
    type: Literal["figure"] = "figure"
    asset_id: Identifier
    caption: Text
    alt_text: Text
    width_cm: float = Field(default=12, gt=0, le=20)


class Table(BlockBase):
    type: Literal["table"] = "table"
    caption: Text
    columns: list[Text] = Field(min_length=1, max_length=10)
    rows: list[list[str]] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def rectangular(self):
        if any(len(row) != len(self.columns) for row in self.rows):
            raise ValueError("Jumlah sel tiap baris harus sama dengan jumlah kolom")
        return self


class Placeholder(BlockBase):
    type: Literal["placeholder"] = "placeholder"
    kind: Literal["screenshot", "text"] = "screenshot"
    instructions: Text
    caption: Text
    height_cm: float = Field(default=4, ge=1, le=12)


Block = Annotated[Paragraph | ListBlock | CodeBlock | ExecutionOutput | Figure | Table | Placeholder,
                  Field(discriminator="type")]


class Section(StrictModel):
    id: Identifier
    role: Literal["introduction", "theory", "methodology", "practicum", "results_discussion",
                  "conclusion", "appendices", "subsection"]
    title: Text
    blocks: list[Block] = Field(default_factory=list)
    children: list[Section] = Field(default_factory=list)


class Author(StrictModel):
    family: str | None = None
    given: str | None = None
    literal: str | None = None

    @model_validator(mode="after")
    def author_name(self):
        if not (self.literal or self.family):
            raise ValueError("Nama keluarga atau nama organisasi wajib diisi")
        if self.literal and (self.family or self.given):
            raise ValueError("Gunakan nama organisasi atau nama personal, bukan keduanya")
        return self


class Source(StrictModel):
    id: Identifier
    type: Literal["book", "article-journal", "webpage", "report"]
    title: Text
    authors: list[Author] = Field(min_length=1)
    year: int | None = Field(default=None, ge=1000, le=2200)
    publisher: str | None = None
    container_title: str | None = None
    volume: str | None = None
    issue: str | None = None
    page: str | None = None
    doi: str | None = None
    url: str | None = None
    verification: Literal["verified", "needs_verification", "rejected"] = "needs_verification"
    verification_note: Text
    verified_at: str | None = None

    @model_validator(mode="after")
    def verification_evidence(self):
        if self.verification == "verified" and not self.verified_at:
            raise ValueError("Sumber terverifikasi harus memiliki waktu pemeriksaan")
        if self.url and not self.url.startswith(("https://", "http://")):
            raise ValueError("URL sumber harus HTTP(S)")
        return self


class Asset(StrictModel):
    id: Identifier
    path: Text
    media_type: Literal["image/png", "image/jpeg"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Evidence(StrictModel):
    id: Identifier
    source_id: Identifier
    locator: Text
    excerpt: Text


class ExecutionRecord(StrictModel):
    id: Identifier
    code_block_id: Identifier
    code_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    kind: Literal["fixture", "sandbox"]
    status: Literal["success", "error", "timeout"]
    exit_code: int | None
    stdout: str
    stderr: str
    stdin: str = ""
    duration_ms: int = Field(ge=0)
    image_digest: str | None = None

    @model_validator(mode="after")
    def consistent_status(self):
        if self.status == "success" and self.exit_code != 0:
            raise ValueError("Eksekusi sukses harus memiliki exit_code 0")
        if self.status == "error" and self.exit_code in (None, 0):
            raise ValueError("Eksekusi error harus memiliki exit_code bukan nol")
        if self.kind == "sandbox" and not self.image_digest:
            raise ValueError("Eksekusi sandbox harus mencatat image digest")
        return self


class Report(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    project_id: Identifier
    metadata: Metadata
    options: Options = Field(default_factory=Options)
    preset_ref: Text = "academic-id-default@1"
    outline_revision: int = Field(ge=1)
    preface: str = ""
    sections: list[Section] = Field(min_length=1)
    sources: list[Source] = Field(default_factory=list)
    assets: list[Asset] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    execution_records: list[ExecutionRecord] = Field(default_factory=list)


class Margins(StrictModel):
    left: float = Field(default=4, ge=1, le=7)
    top: float = Field(default=3, ge=1, le=7)
    right: float = Field(default=3, ge=1, le=7)
    bottom: float = Field(default=3, ge=1, le=7)


class Page(StrictModel):
    size: Literal["A4"] = "A4"
    margins_cm: Margins = Field(default_factory=Margins)

    @model_validator(mode="after")
    def usable(self):
        if 21 - self.margins_cm.left - self.margins_cm.right < 8:
            raise ValueError("Lebar area teks minimal 8 cm")
        return self


class Body(StrictModel):
    font_family: Text = "Times New Roman"
    font_size_pt: float = Field(default=12, ge=8, le=18)
    line_spacing: float = Field(default=1.5, ge=1, le=3)
    alignment: Literal["justify", "left"] = "justify"
    first_line_indent_cm: float = Field(default=1.25, ge=0, le=3)
    space_after_pt: float = Field(default=0, ge=0, le=24)


class Headings(StrictModel):
    uppercase: bool = True
    bold: bool = True
    chapter_alignment: Literal["center", "left"] = "center"
    page_break_before: bool = True
    max_depth: int = Field(default=3, ge=1, le=3)


class Pagination(StrictModel):
    front_format: Literal["lowerRoman", "decimal"] = "lowerRoman"
    body_format: Literal["decimal", "lowerRoman"] = "decimal"
    front_start: int = Field(default=1, ge=1, le=100)
    body_start: int = Field(default=1, ge=1, le=100)
    position: Literal["center", "right"] = "center"


class Captions(StrictModel):
    numbering: Literal["continuous", "chapter"] = "continuous"
    figure_position: Literal["below", "above"] = "below"
    table_position: Literal["above", "below"] = "above"
    require_text_reference: bool = True


class CodeFormat(StrictModel):
    font_family: Text = "Courier New"
    font_size_pt: float = Field(default=10, ge=8, le=14)
    background: str = Field(default="F2F2F2", pattern=r"^[0-9A-Fa-f]{6}$")
    line_spacing: float = Field(default=1, ge=1, le=2)


class FrontMatter(StrictModel):
    approval_sheet: bool = False
    preface: bool = True
    table_of_contents: bool = True
    list_of_figures: bool = True
    list_of_tables: bool = True


class Structure(StrictModel):
    practicum: list[str] = Field(default_factory=lambda: ["introduction", "practicum", "conclusion"])
    default: list[str] = Field(default_factory=lambda: ["introduction", "theory", "methodology", "results_discussion", "conclusion"])


class Preset(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    id: Identifier = "academic-id-default"
    version: int = Field(default=1, ge=1)
    name: Text = "Format Akademik Umum"
    page: Page = Field(default_factory=Page)
    body: Body = Field(default_factory=Body)
    headings: Headings = Field(default_factory=Headings)
    pagination: Pagination = Field(default_factory=Pagination)
    captions: Captions = Field(default_factory=Captions)
    code: CodeFormat = Field(default_factory=CodeFormat)
    front_matter: FrontMatter = Field(default_factory=FrontMatter)
    structure: Structure = Field(default_factory=Structure)


def walk_sections(sections):
    for section in sections:
        yield section
        yield from walk_sections(section.children)


def walk_blocks(report):
    for section in walk_sections(report.sections):
        yield from section.blocks
