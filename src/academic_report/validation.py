from __future__ import annotations

import hashlib
from pathlib import Path
from PIL import Image
from .models import (Report, Preset, walk_sections, walk_blocks, Paragraph, CrossReference,
                     CitationInline, Figure, Table, Placeholder, CodeBlock, ExecutionOutput)


class ReportValidationError(ValueError):
    pass


def safe_asset(root: Path, relative: str) -> Path:
    base = root.resolve()
    candidate = (base / relative).resolve()
    if Path(relative).is_absolute() or not candidate.is_relative_to(base):
        raise ReportValidationError("Path aset harus berada di dalam direktori aset")
    if not candidate.is_file():
        raise ReportValidationError(f"Aset tidak ditemukan: {relative}")
    return candidate


def validate_report(report: Report, preset: Preset, asset_root: Path, *, partial=False):
    errors, warnings = [], []
    sections = list(walk_sections(report.sections))
    blocks = list(walk_blocks(report))
    all_entities = [*sections, *blocks, *report.sources, *report.assets,
                    *report.evidence, *report.execution_records]
    identifiers = [item.id for item in all_entities]
    if len(identifiers) != len(set(identifiers)):
        errors.append("ID harus unik di seluruh laporan")
    if "bibliography" in identifiers:
        errors.append("ID bibliography disediakan untuk daftar pustaka")
    sources = {s.id: s for s in report.sources}
    assets = {a.id: a for a in report.assets}
    executions = {e.id: e for e in report.execution_records}
    evidence_ids = {e.id for e in report.evidence} | set(executions)
    code_blocks = {b.id: b for b in blocks if isinstance(b, CodeBlock)}
    targets = {b.id for b in blocks if isinstance(b, (Figure, Table, Placeholder))}
    references = set()
    if report.preset_ref != f"{preset.id}@{preset.version}":
        errors.append("preset_ref tidak cocok dengan ID dan versi preset")
    if not partial:
        required = preset.structure.practicum if report.metadata.report_type == "practicum" else preset.structure.default
        roles = [s.role for s in report.sections]
        positions = [roles.index(role) for role in required if role in roles]
        if any(role not in roles for role in required):
            errors.append("Bagian wajib belum lengkap: " + ", ".join(required))
        if positions != sorted(positions):
            errors.append("Urutan bagian wajib tidak sesuai preset")
    def depth_check(items, depth=1):
        if items and depth > preset.headings.max_depth:
            errors.append("Kedalaman subjudul melebihi batas preset")
        for item in items:
            depth_check(item.children, depth + 1)
    depth_check(report.sections)
    for ev in report.evidence:
        if ev.source_id not in sources:
            errors.append(f"Sumber bukti tidak ditemukan: {ev.source_id}")
    for b in blocks:
        for ev in b.evidence_refs:
            if ev not in evidence_ids:
                errors.append(f"Bukti tidak ditemukan: {ev}")
        if isinstance(b, Paragraph):
            for inline in b.inlines:
                if isinstance(inline, CrossReference):
                    references.add(inline.target_id)
                    if inline.target_id not in targets:
                        errors.append(f"Rujukan silang tidak ditemukan: {inline.target_id}")
                elif isinstance(inline, CitationInline):
                    for sid in inline.source_ids:
                        if sid not in sources or sources[sid].verification == "rejected":
                            errors.append(f"Sumber sitasi tidak tersedia/ditolak: {sid}")
                        elif sources[sid].verification == "needs_verification":
                            warnings.append(f"Sumber {sid}: [perlu diverifikasi]")
        elif isinstance(b, Figure) and b.asset_id not in assets:
            errors.append(f"Aset gambar tidak ditemukan: {b.asset_id}")
        elif isinstance(b, ExecutionOutput) and b.execution_id not in executions:
            errors.append(f"Rekaman eksekusi tidak ditemukan: {b.execution_id}")
        elif isinstance(b, Placeholder) and b.kind == "screenshot" and not report.options.screenshot_placeholders:
            errors.append("Placeholder screenshot dinonaktifkan pada opsi laporan")
    if preset.captions.require_text_reference:
        for target in sorted(targets - references):
            errors.append(f"Gambar/tabel/placeholder belum dirujuk di teks: {target}")
    filenames = [b.filename.casefold() for b in code_blocks.values()]
    if len(filenames) != len(set(filenames)):
        errors.append("Nama file kode harus unik tanpa membedakan huruf besar/kecil")
    for name in filenames:
        if name.split('.')[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}:
            errors.append("Nama file kode merupakan nama perangkat Windows")
    for execution in report.execution_records:
        code = code_blocks.get(execution.code_block_id)
        if not code or hashlib.sha256(code.code.encode()).hexdigest() != execution.code_sha256:
            errors.append(f"Hash kode tidak cocok dengan rekaman: {execution.id}")
        if execution.kind == "fixture":
            warnings.append(f"{execution.id}: fixture pengujian, bukan hasil sandbox")
        if execution.status != "success":
            warnings.append(f"{execution.id}: eksekusi {execution.status}")
    if report.metadata.logo_asset_id and report.metadata.logo_asset_id not in assets:
        errors.append("Aset logo tidak ditemukan")
    for asset in report.assets:
        try:
            path = safe_asset(asset_root, asset.path)
            if path.stat().st_size > 20 * 1024 * 1024:
                raise ReportValidationError("Gambar melebihi 20 MB")
            if hashlib.sha256(path.read_bytes()).hexdigest() != asset.sha256:
                raise ReportValidationError("Checksum gambar tidak cocok")
            with Image.open(path) as im:
                if im.width * im.height > 40_000_000:
                    raise ReportValidationError("Gambar melebihi batas 40 megapiksel")
                expected = {"image/png": "PNG", "image/jpeg": "JPEG"}[asset.media_type]
                if im.format != expected:
                    raise ReportValidationError("Isi gambar tidak cocok dengan MIME")
                im.verify()
        except Exception as exc:
            errors.append(f"Aset {asset.id}: {exc}")
    if errors:
        raise ReportValidationError("\n".join(errors))
    return list(dict.fromkeys(warnings))
