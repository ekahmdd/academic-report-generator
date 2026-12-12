import hashlib
import pytest
from pydantic import ValidationError
from docx import Document
from academic_report.models import Paragraph, TextInline, CodeBlock, ExecutionRecord, Section, Author, walk_blocks
from academic_report.renderer import render_docx
from academic_report.validation import validate_report, ReportValidationError
from academic_report.cli import main


def test_code_filename_must_match_language():
    with pytest.raises(ValidationError, match="ekstensi"):
        CodeBlock(id="code", filename="run.exe", code="print(1)")


def test_success_record_requires_zero_exit():
    with pytest.raises(ValidationError, match="exit_code"):
        ExecutionRecord(id="run", code_block_id="code", code_sha256="0" * 64,
                        kind="fixture", status="success", exit_code=1, stdout="", stderr="", duration_ms=0)


def test_depth_limit(report, preset, assets):
    child = report.sections[0].children[0]
    child.children = [Section(id="sub-3", role="subsection", title="Tingkat tiga",
                             children=[Section(id="sub-4", role="subsection", title="Tingkat empat")])]
    with pytest.raises(ReportValidationError, match="Kedalaman"):
        validate_report(report, preset, assets)


def test_failed_execution_preserves_real_stderr(report, preset, assets, tmp_path):
    execution = report.execution_records[0]
    execution.status, execution.exit_code = "error", 1
    execution.stdout, execution.stderr = "", "ZeroDivisionError: division by zero"
    paths, warnings = render_docx(report, preset, assets, tmp_path)
    text = "\n".join(p.text for p in Document(paths[0]).paragraphs)
    assert "ZeroDivisionError: division by zero" in text
    assert "80.0" not in text
    assert any("eksekusi error" in warning for warning in warnings)


def test_appendix_after_bibliography(report, preset, assets, tmp_path):
    report.sections.append(Section(id="appendix", role="appendices", title="Lampiran",
                                  blocks=[Paragraph(id="p-appendix", inlines=[TextInline(text="Lampiran contoh.")])]))
    paths, _ = render_docx(report, preset, assets, tmp_path)
    doc = Document(paths[0])
    paragraphs = doc.paragraphs
    bib_index = next(i for i, p in enumerate(paragraphs) if p.style.name == "Front Title" and p.text == "DAFTAR PUSTAKA")
    app_index = next(i for i, p in enumerate(paragraphs) if p.style.name == "Heading 1" and p.text == "LAMPIRAN")
    assert bib_index < app_index


def test_conversion_failure_publishes_no_partial_files(assets, tmp_path):
    out = tmp_path / "out"
    result = main(["render", str(assets / "report.json"), "--out", str(out), "--soffice", str(tmp_path / "missing")])
    assert result == 1
    assert not list(out.iterdir())


def test_logo_and_approval_sheet(report, preset, assets, tmp_path):
    report.metadata.logo_asset_id = "sample-image"
    preset.front_matter.approval_sheet = True
    paths, _ = render_docx(report, preset, assets, tmp_path)
    doc = Document(paths[0])
    assert len(doc.inline_shapes) == 2
    assert any(p.text == "LEMBAR PENGESAHAN" for p in doc.paragraphs)


def test_disabled_placeholder_rejected(report, preset, assets):
    report.options.screenshot_placeholders = False
    with pytest.raises(ReportValidationError, match="dinonaktifkan"):
        validate_report(report, preset, assets)
