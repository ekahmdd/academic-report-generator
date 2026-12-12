from __future__ import annotations
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from .models import Report, Preset, CodeBlock, walk_blocks
from .renderer import render_docx
from .conversion import convert


def load(path, model):
    return model.model_validate_json(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Renderer laporan akademik tahap 1")
    commands = parser.add_subparsers(dest="command", required=True)
    schema = commands.add_parser("schemas", help="Ekspor JSON Schema dan preset default")
    schema.add_argument("--out", type=Path, required=True)
    render = commands.add_parser("render", help="Render JSON menjadi DOCX/PDF")
    render.add_argument("report", type=Path)
    render.add_argument("--preset", type=Path)
    render.add_argument("--assets", type=Path)
    render.add_argument("--out", type=Path, required=True)
    render.add_argument("--format", choices=["docx", "both"], default="both")
    render.add_argument("--soffice")
    render.add_argument("--split", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "schemas":
            write_json(args.out / "report.schema.json", Report.model_json_schema())
            write_json(args.out / "preset.schema.json", Preset.model_json_schema())
            write_json(args.out / "default.preset.json", Preset().model_dump())
            print("Skema dan preset berhasil dibuat.")
            return 0
        report = load(args.report, Report)
        preset = load(args.preset, Preset) if args.preset else Preset()
        if args.split:
            report.options.split_mode = "intro_practicum"
        root = args.assets or args.report.parent
        # Use a fresh destination to avoid mixing revisions or retaining stale PDFs.
        if args.out.exists() and any(args.out.iterdir()):
            raise ValueError("Direktori keluaran harus kosong; gunakan direktori baru untuk tiap revisi")
        args.out.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".academic-report-", dir=args.out.parent, ignore_cleanup_errors=True) as scratch:
            staging = Path(scratch) / "complete"
            staging.mkdir()
            paths, warnings = render_docx(report, preset, root, Path(scratch) / "raw")
            outputs = []
            import shutil
            for path in paths:
                if args.format == "both":
                    outputs.extend(convert(path, staging, args.soffice))
                else:
                    target = staging / path.name
                    shutil.copy2(path, target)
                    outputs.append(target)
            # Publish only after every document has rendered successfully.
            published = []
            for path in outputs:
                destination = args.out / path.name
                shutil.copy2(path, destination)
                published.append(destination)
            outputs = published
        if args.format == "docx":
            warnings.append("DOCX mentah: field daftar isi/halaman belum diperbarui. Jalankan ekspor both sebelum penyerahan.")
        if report.options.include_source_code:
            code_dir = args.out / "source"
            code_dir.mkdir(exist_ok=True)
            for block in walk_blocks(report):
                if isinstance(block, CodeBlock):
                    (code_dir / block.filename).write_text(block.code, encoding="utf-8")
                    outputs.append(code_dir / block.filename)
        write_json(args.out / "report.json", report.model_dump())
        write_json(args.out / "preset.resolved.json", preset.model_dump())
        manifest = {
            "stage": 1, "draft": True, "warnings": warnings,
            "fields_updated": args.format == "both",
            "report_sha256": hashlib.sha256(report.model_dump_json().encode()).hexdigest(),
            "files": [{"name": str(p.relative_to(args.out)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in outputs]
        }
        write_json(args.out / "manifest.json", manifest)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print("Gagal: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
