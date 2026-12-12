from pathlib import Path
from zipfile import ZipFile
from lxml import etree
from docx import Document
import pytest
from academic_report.renderer import render_docx, split_reports
from academic_report.citations import Citations
from academic_report.models import Source, CitationInline, Paragraph
from academic_report.cli import main

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def test_docx_layout_and_integrity(report, preset, assets, tmp_path):
    paths, _ = render_docx(report, preset, assets, tmp_path)
    doc = Document(paths[0])
    assert len(doc.sections) == 3
    for section in doc.sections:
        assert abs(section.page_width.cm - 21) < .01
        assert abs(section.page_height.cm - 29.7) < .01
        assert abs(section.left_margin.cm - 4) < .01
        assert abs(section.top_margin.cm - 3) < .01
    assert doc.styles["Normal"].font.name == "Times New Roman"
    assert doc.styles["Normal"].font.size.pt == 12
    assert doc.styles["Normal"].paragraph_format.line_spacing == 1.5
    with ZipFile(paths[0]) as z:
        xml = etree.fromstring(z.read("word/document.xml"))
        formats = xml.xpath("//w:sectPr/w:pgNumType/@w:fmt", namespaces=NS)
        assert formats == ["lowerRoman", "decimal"]
        bookmarks = set(xml.xpath("//w:bookmarkStart/@w:name", namespaces=NS))
        page_refs = [s.split()[1] for s in xml.xpath("//w:instrText/text()", namespaces=NS) if "PAGEREF" in s]
        assert set(page_refs) <= bookmarks
        assert len(page_refs) >= 10
        assert xml.xpath("//w:tblHeader", namespaces=NS)
        assert xml.xpath("//w:numPr", namespaces=NS)
        styles = z.read("word/styles.xml").decode()
        assert "Courier New" in styles and "F2F2F2" in styles
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "FIXTURE TES, BUKAN HASIL SANDBOX" in text
    assert "[perlu diverifikasi]" in text
    assert "80.0" in text
    bibliography = [p for p in doc.paragraphs if p.style.name == "Bibliography"]
    assert bibliography and any(r.italic for r in bibliography[0].runs)


def test_preset_changes_are_applied(report, preset, assets, tmp_path):
    preset.body.font_size_pt = 11
    preset.page.margins_cm.left = 3.5
    preset.captions.numbering = "chapter"
    paths, _ = render_docx(report, preset, assets, tmp_path)
    doc = Document(paths[0])
    assert doc.styles["Normal"].font.size.pt == 11
    assert abs(doc.sections[0].left_margin.cm - 3.5) < .01
    assert any("Gambar 2.1" in p.text for p in doc.paragraphs)


def test_split_has_independent_numbering_and_references(report, preset, assets, tmp_path):
    report.options.split_mode = "intro_practicum"
    paths, _ = render_docx(report, preset, assets, tmp_path)
    assert [p.stem for p in paths] == ["pendahuluan", "praktikum"]
    docs = [Document(p) for p in paths]
    assert not any(p.style.name == "Bibliography" for p in docs[0].paragraphs)
    assert any(p.style.name == "Bibliography" for p in docs[1].paragraphs)
    for doc in docs:
        xml = doc.sections[-1]._sectPr
        assert xml.xpath('./w:pgNumType/@w:start') == ["1"]


@pytest.mark.parametrize("style", ["APA", "IEEE"])
def test_citation_order_and_repeated_sources(report, style):
    report.options.citation_style = style
    first = Source.model_validate({**report.sources[0].model_dump(), "id": "zeta", "title": "Zeta source", "authors": [{"literal": "Zeta"}]})
    second = Source.model_validate({**first.model_dump(), "id": "alpha", "title": "Alpha source", "authors": [{"literal": "Alpha"}]})
    report.sources = [first, second]
    report.sections = [report.sections[0]]
    report.sections[0].blocks = [Paragraph(id="c1", inlines=[CitationInline(source_ids=["zeta"])]), Paragraph(id="c2", inlines=[CitationInline(source_ids=["alpha"])]), Paragraph(id="c3", inlines=[CitationInline(source_ids=["zeta"])])]
    citations = Citations(report)
    bib = citations.bibliography()
    assert len(bib) == 2
    if style == "APA":
        assert "Alpha" in bib[0]
    else:
        assert "Zeta" in bib[0]
        assert citations.display["c1", 0].startswith("[1]")
        assert citations.display["c2", 0].startswith("[2]")
        assert citations.display["c3", 0].startswith("[1]")
        assert bib[0].count("[1]") == 1


def test_cli_preserves_source_and_marks_raw_docx(assets, tmp_path):
    assert main(["render", str(assets / "report.json"), "--out", str(tmp_path / "out"), "--format", "docx"]) == 0
    import json
    manifest = json.loads((tmp_path / "out/manifest.json").read_text())
    assert manifest["fields_updated"] is False
    assert (tmp_path / "out/source/rata_rata.py").read_text().endswith("print(rata_rata)\n")
    assert main(["render", str(assets / "report.json"), "--out", str(tmp_path / "out"), "--format", "docx"]) == 1
