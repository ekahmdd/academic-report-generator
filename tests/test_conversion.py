import os
from pathlib import Path
import pytest
from pypdf import PdfReader
from docx import Document
from academic_report.conversion import convert, ConversionError
from academic_report.renderer import render_docx
from academic_report.models import Table, Paragraph, CrossReference, TextInline


def test_missing_converter_is_explicit(tmp_path):
    with pytest.raises(ConversionError, match="LibreOffice tidak ditemukan"):
        convert(tmp_path / "input.docx", tmp_path, str(tmp_path / "missing-binary"))


@pytest.mark.skipif(not os.environ.get("LIBREOFFICE_BIN"), reason="Set LIBREOFFICE_BIN for real conversion")
@pytest.mark.parametrize("style,split", [("APA", False), ("IEEE", True)])
def test_real_docx_pdf_fields_and_split(report, preset, assets, tmp_path, style, split):
    report.options.citation_style = style
    report.options.split_mode = "intro_practicum" if split else "single"
    paths, _ = render_docx(report, preset, assets, tmp_path / "raw")
    for path in paths:
        docx, pdf = convert(path, tmp_path / path.stem)
        reader = PdfReader(pdf)
        texts = [page.extract_text() or "" for page in reader.pages]
        assert len(texts) >= 4
        assert all(abs(float(p.mediabox.width) - 595.3) < 1 for p in reader.pages)
        assert not any("Error!" in text or "Reference source not found" in text for text in texts)
        contents = next(text for text in texts if "DAFTAR ISI" in text)
        assert "PENDAHULUAN" in contents or "PRAKTIKUM" in contents
        assert not any(line.strip() == "0" for line in contents.splitlines())
        assert "i" in [line.strip() for line in texts[1].splitlines()]
        # Read actual cached field results in the DOCX emitted by LibreOffice.
        doc = Document(docx)
        assert not any(p.text.rstrip().endswith("\t0") for p in doc.paragraphs)
        if path.stem != "pendahuluan":
            assert any("80.0" in text for text in texts)
            assert any("FIXTURE TES" in text for text in texts)
            assert any("[perlu diverifikasi]" in text for text in texts)


@pytest.mark.skipif(not os.environ.get("LIBREOFFICE_BIN"), reason="Set LIBREOFFICE_BIN for real conversion")
def test_long_table_repeats_header_and_preserves_last_row(report, preset, assets, tmp_path):
    table = next(b for b in report.sections[1].children[0].blocks if isinstance(b, Table))
    table.rows = [[str(i), "Baris data " + str(i)] for i in range(1, 101)]
    paths, _ = render_docx(report, preset, assets, tmp_path / "raw")
    _, pdf = convert(paths[0], tmp_path / "complete")
    texts = [page.extract_text() or "" for page in PdfReader(pdf).pages]
    assert any("Baris data 100" in t for t in texts)
    assert sum("Urutan" in t and "Nilai" in t for t in texts) >= 3
