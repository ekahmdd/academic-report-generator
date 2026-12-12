from __future__ import annotations

import hashlib
from pathlib import Path
from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image
from html.parser import HTMLParser
from .models import *
from .validation import validate_report, safe_asset
from .citations import Citations


def element(tag, **attrs):
    node = OxmlElement("w:" + tag)
    for key, value in attrs.items():
        node.set(qn("w:" + key), str(value))
    return node


def field(paragraph, instruction, cached="1"):
    paragraph.add_run()._r.append(element("fldChar", fldCharType="begin"))
    node = element("instrText")
    node.set(qn("xml:space"), "preserve")
    node.text = " " + instruction + " "
    paragraph.add_run()._r.append(node)
    paragraph.add_run()._r.append(element("fldChar", fldCharType="separate"))
    paragraph.add_run(cached)
    paragraph.add_run()._r.append(element("fldChar", fldCharType="end"))


def bookmark_name(identifier):
    return "a" + hashlib.sha256(identifier.encode()).hexdigest()[:30]


def roman(value):
    result = ""
    for number, letters in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
                            (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
                            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        while value >= number:
            result += letters
            value -= number
    return result


class CSLRuns(HTMLParser):
    """Convert only trusted CSL formatter markup to native Word formatting."""
    def __init__(self, paragraph):
        super().__init__(convert_charrefs=True)
        self.paragraph, self.stack = paragraph, []

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            self.stack.remove(tag)

    def handle_data(self, data):
        run = self.paragraph.add_run(data)
        run.italic = any(x in self.stack for x in ("i", "em"))
        run.bold = any(x in self.stack for x in ("b", "strong"))
        run.font.superscript = "sup" in self.stack


def csl_runs(paragraph, text):
    CSLRuns(paragraph).feed(text)


class Renderer:
    def __init__(self, report: Report, preset: Preset, asset_root: Path):
        self.report, self.preset, self.asset_root = report, preset, asset_root
        self.doc = Document()
        self.citations = Citations(report)
        self.bookmark_counter = 0
        self.assets = {a.id: a for a in report.assets}
        self.executions = {e.id: e for e in report.execution_records}
        self.labels, self.outline, self.figures, self.tables = {}, [], [], []
        self.en = report.options.language == "en"
        self.prepare_indices()
        self.setup_styles()
        self.num_id = self.setup_numbering()

    def tr(self, id_text, en_text):
        return en_text if self.en else id_text

    def prepare_indices(self):
        counters = {"figure": 0, "table": 0}
        for chapter, section in enumerate(self.report.sections, 1):
            chapter_counters = {"figure": 0, "table": 0}
            def visit(item, path):
                title = item.title.upper() if len(path) == 1 and self.preset.headings.uppercase else item.title
                if len(path) == 1:
                    prefix = self.tr("BAB", "CHAPTER") + " " + roman(path[0])
                else:
                    prefix = ".".join(map(str, path))
                self.outline.append((item.id, f"{prefix} {title}", len(path)))
                for b in item.blocks:
                    if isinstance(b, (Figure, Placeholder, Table)):
                        kind = "table" if isinstance(b, Table) else "figure"
                        counters[kind] += 1
                        chapter_counters[kind] += 1
                        number = str(counters[kind]) if self.preset.captions.numbering == "continuous" else f"{chapter}.{chapter_counters[kind]}"
                        label = self.tr("Tabel", "Table") if kind == "table" else self.tr("Gambar", "Figure")
                        self.labels[b.id] = f"{label} {number}"
                        (self.tables if kind == "table" else self.figures).append((b.id, self.labels[b.id] + ". " + b.caption, 1))
                for i, child in enumerate(item.children, 1):
                    visit(child, [*path, i])
            visit(section, [chapter])

    def setup_styles(self):
        p = self.preset
        for name in ["Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3", "Caption", "Footer", "List Bullet", "List Number"]:
            style = self.doc.styles[name]
            style.font.name = p.body.font_family
            style.font.size = Pt(p.body.font_size_pt)
            style.font.color.rgb = RGBColor(0, 0, 0)
            rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for attr in list(rfonts.attrib):
                if "Theme" in attr:
                    del rfonts.attrib[attr]
            rfonts.set(qn("w:eastAsia"), p.body.font_family)
            style.paragraph_format.line_spacing = p.body.line_spacing
            style.paragraph_format.space_after = Pt(p.body.space_after_pt)
            style.paragraph_format.widow_control = True
        normal = self.doc.styles["Normal"].paragraph_format
        normal.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if p.body.alignment == "justify" else WD_ALIGN_PARAGRAPH.LEFT
        normal.first_line_indent = Cm(p.body.first_line_indent_cm)
        for level in range(1, 4):
            style = self.doc.styles[f"Heading {level}"]
            style.font.bold = p.headings.bold
            style.paragraph_format.first_line_indent = Cm(0)
            style.paragraph_format.space_before = Pt(12 if level > 1 else 0)
            style.paragraph_format.space_after = Pt(12)
            style.paragraph_format.keep_with_next = True
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 and p.headings.chapter_alignment == "center" else WD_ALIGN_PARAGRAPH.LEFT
        for name in ("Front Title", "Index Entry", "Code", "Bibliography", "Figure Caption", "Table Caption"):
            self.doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            self.doc.styles[name].base_style = self.doc.styles["Normal"]
            self.doc.styles[name].paragraph_format.first_line_indent = Cm(0)
        ft = self.doc.styles["Front Title"]
        ft.font.bold = True
        ft.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        ft.paragraph_format.space_after = Pt(18)
        ft.paragraph_format.keep_with_next = True
        for name in ("Figure Caption", "Table Caption"):
            s = self.doc.styles[name]
            s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            s.paragraph_format.space_after = Pt(6)
        self.doc.styles["Index Entry"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        bib = self.doc.styles["Bibliography"].paragraph_format
        bib.left_indent, bib.first_line_indent = Cm(1.25), Cm(-1.25)
        bib.space_after = Pt(6)
        code = self.doc.styles["Code"]
        code.font.name, code.font.size = p.code.font_family, Pt(p.code.font_size_pt)
        code.paragraph_format.line_spacing = p.code.line_spacing
        code.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        code.paragraph_format.space_after = Pt(6)
        code.element.get_or_add_pPr().append(element("shd", fill=p.code.background))
        self.doc.settings.element.append(element("updateFields", val="true"))
        self.doc.core_properties.author = self.report.metadata.author_name
        self.doc.core_properties.title = self.report.metadata.title
        self.doc.core_properties.comments = "Draf otomatis; wajib ditinjau pengguna."

    def setup_numbering(self):
        numbering = self.doc.part.numbering_part.element
        aid = max([int(x.get(qn("w:abstractNumId"))) for x in numbering.findall(qn("w:abstractNum"))] + [0]) + 1
        nid = max([int(x.get(qn("w:numId"))) for x in numbering.findall(qn("w:num"))] + [0]) + 1
        abstract = element("abstractNum", abstractNumId=aid)
        abstract.append(element("multiLevelType", val="multilevel"))
        for level in range(3):
            lvl = element("lvl", ilvl=level)
            lvl.append(element("start", val=1))
            lvl.append(element("numFmt", val="upperRoman" if level == 0 else "decimal"))
            lvl.append(element("pStyle", val=f"Heading{level + 1}"))
            prefix = self.tr("BAB", "CHAPTER") + " %1" if level == 0 else ".".join(f"%{i + 1}" for i in range(level + 1))
            lvl.append(element("lvlText", val=prefix))
            lvl.append(element("suff", val="space"))
            if level:
                lvl.append(element("isLgl"))
            abstract.append(lvl)
        numbering.append(abstract)
        num = element("num", numId=nid)
        num.append(element("abstractNumId", val=aid))
        numbering.append(num)
        return nid

    def setup_section(self, section, numbering=None, start=1):
        page = self.preset.page
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        for side in ["left", "top", "right", "bottom"]:
            setattr(section, side + "_margin", Cm(getattr(page.margins_cm, side)))
        section.footer_distance = Cm(1.5)
        section.header_distance = Cm(1)
        section.footer.is_linked_to_previous = False
        section.header.is_linked_to_previous = False
        for node in list(section._sectPr.findall(qn("w:pgNumType"))):
            section._sectPr.remove(node)
        if numbering:
            section._sectPr.append(element("pgNumType", fmt=numbering, start=start))
            p = section.footer.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if self.preset.pagination.position == "center" else WD_ALIGN_PARAGRAPH.RIGHT
            field(p, "PAGE", "i" if numbering == "lowerRoman" else "1")

    def bookmark(self, paragraph, identifier):
        self.bookmark_counter += 1
        start = element("bookmarkStart", id=self.bookmark_counter, name=bookmark_name(identifier))
        end = element("bookmarkEnd", id=self.bookmark_counter)
        paragraph._p.insert(0 if paragraph._p.pPr is None else 1, start)
        paragraph._p.append(end)

    def front_title(self, text):
        return self.doc.add_paragraph(text, "Front Title")

    def cover(self, suffix):
        m = self.report.metadata
        self.setup_section(self.doc.sections[0])
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(24)
        p.paragraph_format.first_line_indent = Cm(0)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(self.tr("LAPORAN PRAKTIKUM" if m.report_type == "practicum" else "LAPORAN AKADEMIK", "ACADEMIC REPORT")).bold = True
        self.front_title(m.title.upper())
        if suffix:
            self.front_title(suffix.upper())
        if m.logo_asset_id:
            asset = self.assets[m.logo_asset_id]
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
            p.add_run().add_picture(str(safe_asset(self.asset_root, asset.path)), width=Cm(3))
        else:
            p = self.doc.add_paragraph(self.tr("[Logo institusi belum diberikan]", "[Institution logo not supplied]"))
            p.paragraph_format.first_line_indent = Cm(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(24)
            p.paragraph_format.space_after = Pt(24)
        for text in [m.course, self.tr("Disusun oleh:", "Prepared by:"), m.author_name,
                     "NIM: " + m.student_id, self.tr("Dosen pengampu:", "Lecturer:"), m.lecturer]:
            p = self.doc.add_paragraph(text)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
        p = self.doc.add_paragraph()
        p.paragraph_format.space_after = Pt(12)
        for text in [m.study_program, m.faculty, m.university, str(m.year)]:
            p = self.doc.add_paragraph(text.upper())
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
            p.runs[0].bold = True
        p = self.doc.add_paragraph(self.tr("DRAF - WAJIB DITINJAU PENGGUNA", "DRAFT - USER REVIEW REQUIRED"))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(12)
        p.runs[0].italic = True
        p.runs[0].font.size = Pt(10)

    def index(self, title, entries):
        self.front_title(title)
        width = 21 - self.preset.page.margins_cm.left - self.preset.page.margins_cm.right
        for identifier, title, depth in entries:
            p = self.doc.add_paragraph(style="Index Entry")
            p.paragraph_format.left_indent = Cm((depth - 1) * 0.5)
            p.paragraph_format.tab_stops.add_tab_stop(Cm(width - 0.2), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            p.add_run(title + "\t")
            field(p, f"PAGEREF {bookmark_name(identifier)} \\h", "0")

    def front(self):
        fm = self.preset.front_matter
        section = self.doc.add_section(WD_SECTION_START.NEW_PAGE)
        self.setup_section(section, self.preset.pagination.front_format, self.preset.pagination.front_start)
        first = True
        def next_page():
            nonlocal first
            if not first:
                self.doc.add_page_break()
            first = False
        if fm.approval_sheet:
            next_page()
            self.front_title(self.tr("LEMBAR PENGESAHAN", "APPROVAL SHEET"))
            self.doc.add_paragraph(self.report.metadata.title)
            self.doc.add_paragraph(self.tr("Tanggal pengesahan: __________________", "Approval date: __________________"))
            p = self.doc.add_paragraph(self.tr("Dosen pengampu", "Lecturer"))
            p.paragraph_format.keep_with_next = True
            p = self.doc.add_paragraph(self.report.metadata.lecturer)
            p.paragraph_format.space_before = Pt(48)
        if fm.preface:
            next_page()
            self.front_title(self.tr("KATA PENGANTAR", "PREFACE"))
            self.doc.add_paragraph(self.report.preface or self.tr("[Kata pengantar belum diisi.]", "[Preface not supplied.]"))
            p = self.doc.add_paragraph(self.tr("Draf otomatis. Pengguna wajib meninjau isi, sumber, dan hasil sebelum mengumpulkan laporan.", "Automated draft. Review content, sources, and results before submission."))
            p.runs[0].italic = True
        if fm.table_of_contents:
            next_page()
            entries = list(self.outline)
            if self.citations.bibliography():
                appendix_ids = {s.id for s in self.report.sections if s.role == "appendices"}
                index = next((i for i, entry in enumerate(entries) if entry[0] in appendix_ids), len(entries))
                entries.insert(index, ("bibliography", self.tr("DAFTAR PUSTAKA", "REFERENCES"), 1))
            self.index(self.tr("DAFTAR ISI", "CONTENTS"), entries)
        if (fm.list_of_figures and self.figures) or (fm.list_of_tables and self.tables):
            next_page()
            if fm.list_of_figures and self.figures:
                self.index(self.tr("DAFTAR GAMBAR", "LIST OF FIGURES"), self.figures)
            if fm.list_of_tables and self.tables:
                if fm.list_of_figures and self.figures:
                    self.doc.add_paragraph()
                self.index(self.tr("DAFTAR TABEL", "LIST OF TABLES"), self.tables)
        if first:
            self.front_title(self.tr("CATATAN DRAF", "DRAFT NOTE"))
            self.doc.add_paragraph(self.tr("Draf otomatis yang wajib ditinjau pengguna.", "Automated draft requiring user review."))

    def caption(self, b):
        kind = "Table Caption" if isinstance(b, Table) else "Figure Caption"
        p = self.doc.add_paragraph(self.labels[b.id] + ". " + b.caption, kind)
        self.bookmark(p, b.id)
        return p

    def render_block(self, b):
        if isinstance(b, Paragraph):
            p = self.doc.add_paragraph()
            for i, inline in enumerate(b.inlines):
                if isinstance(inline, TextInline):
                    run = p.add_run(inline.text)
                    run.bold, run.italic = inline.bold, inline.italic
                elif isinstance(inline, CitationInline):
                    csl_runs(p, self.citations.display[b.id, i])
                else:
                    p.add_run(self.labels[inline.target_id])
        elif isinstance(b, ListBlock):
            for text in b.items:
                p = self.doc.add_paragraph(text, "List Number" if b.ordered else "List Bullet")
                p.paragraph_format.first_line_indent = Cm(-0.5)
                p.paragraph_format.left_indent = Cm(0.75)
        elif isinstance(b, CodeBlock):
            p = self.doc.add_paragraph(b.filename)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.first_line_indent = Cm(0)
            self.doc.add_paragraph(b.code, "Code")
        elif isinstance(b, ExecutionOutput):
            execution = self.executions[b.execution_id]
            label = self.tr("Output", "Output") + f" ({execution.status})"
            if execution.kind == "fixture":
                label += self.tr(" - FIXTURE TES, BUKAN HASIL SANDBOX", " - TEST FIXTURE, NOT SANDBOX OUTPUT")
            p = self.doc.add_paragraph(label)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.first_line_indent = Cm(0)
            text = "stdout:\n" + (execution.stdout or "(kosong)")
            if execution.stderr:
                text += "\nstderr:\n" + execution.stderr
            self.doc.add_paragraph(text, "Code")
        elif isinstance(b, (Figure, Placeholder)):
            before = self.preset.captions.figure_position == "above"
            if before:
                self.caption(b).paragraph_format.keep_with_next = True
            if isinstance(b, Figure):
                path = safe_asset(self.asset_root, self.assets[b.asset_id].path)
                p = self.doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.first_line_indent = Cm(0)
                usable = 21 - self.preset.page.margins_cm.left - self.preset.page.margins_cm.right
                with Image.open(path) as im:
                    width = min(b.width_cm, usable, 16 * im.width / im.height)
                shape = p.add_run().add_picture(str(path), width=Cm(width))
                shape._inline.docPr.set("descr", b.alt_text)
                p.paragraph_format.keep_with_next = not before
            else:
                table = self.doc.add_table(rows=1, cols=1)
                table.style = "Table Grid"
                table.rows[0].height, table.rows[0].height_rule = Cm(b.height_cm), WD_ROW_HEIGHT_RULE.AT_LEAST
                table.rows[0]._tr.get_or_add_trPr().append(element("cantSplit"))
                p = table.cell(0, 0).paragraphs[0]
                p.text = self.tr("[TEMPAT SCREENSHOT]\n", "[SCREENSHOT PLACEHOLDER]\n") + b.instructions
                p.paragraph_format.first_line_indent = Cm(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.keep_with_next = not before
            if not before:
                self.caption(b)
        elif isinstance(b, Table):
            before = self.preset.captions.table_position == "above"
            if before:
                self.caption(b).paragraph_format.keep_with_next = True
            table = self.doc.add_table(rows=1, cols=len(b.columns))
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            width = (21 - self.preset.page.margins_cm.left - self.preset.page.margins_cm.right) / len(b.columns)
            for col in table.columns:
                col.width = Cm(width)
            table.rows[0]._tr.get_or_add_trPr().append(element("tblHeader"))
            for cell, text in zip(table.rows[0].cells, b.columns):
                cell.text = text
                cell._tc.get_or_add_tcPr().append(element("shd", fill="EEEEEE"))
                cell.paragraphs[0].runs[0].bold = True
            for row in b.rows:
                for cell, text in zip(table.add_row().cells, row):
                    cell.text = text
            for index, row in enumerate(table.rows):
                row._tr.get_or_add_trPr().append(element("cantSplit"))
                for cell in row.cells:
                    cell.width = Cm(width)
                    for p in cell.paragraphs:
                        p.paragraph_format.first_line_indent = Cm(0)
                        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        p.paragraph_format.keep_with_next = index == 0
            if not before:
                self.caption(b)

    def render_section(self, item, depth=1, first=False):
        p = self.doc.add_paragraph(style=f"Heading {depth}")
        p.paragraph_format.page_break_before = depth == 1 and not first and self.preset.headings.page_break_before
        p.add_run(item.title.upper() if depth == 1 and self.preset.headings.uppercase else item.title)
        numpr = element("numPr")
        numpr.append(element("ilvl", val=depth - 1))
        numpr.append(element("numId", val=self.num_id))
        p._p.get_or_add_pPr().append(numpr)
        self.bookmark(p, item.id)
        for b in item.blocks:
            self.render_block(b)
        for child in item.children:
            self.render_section(child, depth + 1)

    def save(self, path: Path, suffix=""):
        self.cover(suffix)
        self.front()
        section = self.doc.add_section(WD_SECTION_START.NEW_PAGE)
        self.setup_section(section, self.preset.pagination.body_format, self.preset.pagination.body_start)
        main = [s for s in self.report.sections if s.role != "appendices"]
        for i, item in enumerate(main):
            self.render_section(item, first=i == 0)
        entries = self.citations.bibliography()
        if entries:
            self.doc.add_page_break()
            p = self.front_title(self.tr("DAFTAR PUSTAKA", "REFERENCES"))
            self.bookmark(p, "bibliography")
            for text in entries:
                csl_runs(self.doc.add_paragraph(style="Bibliography"), text)
        for item in self.report.sections:
            if item.role == "appendices":
                self.render_section(item)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(path)


def split_reports(report):
    if report.options.split_mode == "single":
        return [("laporan", "", report)]
    if report.metadata.report_type != "practicum":
        raise ValueError("Pemisahan Pendahuluan/Praktikum hanya untuk laporan praktikum")
    result = []
    for name, title, roles in [("pendahuluan", "Pendahuluan", {"introduction", "theory"}),
                              ("praktikum", "Praktikum", {"methodology", "practicum", "results_discussion", "conclusion", "appendices"})]:
        data = report.model_dump()
        data["sections"] = [s.model_dump() for s in report.sections if s.role in roles]
        if not data["sections"]:
            raise ValueError(f"Bagian {title} kosong")
        part = Report.model_validate(data)
        ids = {b.id for b in walk_blocks(part)}
        part.execution_records = [e for e in report.execution_records if e.code_block_id in ids]
        result.append((name, title, part))
    return result


def render_docx(report, preset, asset_root, output_dir):
    warnings = validate_report(report, preset, asset_root)
    results = []
    parts = split_reports(report)
    for _, _, part in parts:
        validate_report(part, preset, asset_root, partial=True)
    for name, title, part in parts:
        path = output_dir / (name + ".docx")
        Renderer(part, preset, asset_root).save(path, title)
        results.append(path)
    return results, warnings
