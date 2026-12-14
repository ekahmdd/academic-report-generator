import argparse
import json
from pathlib import Path
from academic_report.models import Metadata
from .contracts import ProjectInput, PipelineError
from .engine import Pipeline
from .llm import FixtureProvider
from .store import Store


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pipeline laporan akademik")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Demo teks sintetis tanpa API, antivirus eksternal, atau eksekusi kode")
    demo.add_argument("--out", type=Path, required=True)
    demo.add_argument("--render", choices=["none", "docx", "both"], default="none")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        parser.error("Direktori demo harus kosong")
    args.out.mkdir(parents=True, exist_ok=True)
    class GeneratedTextScanner:
        def scan(self, path):
            # CLI demo can only ingest the hardcoded synthetic bytes below.
            if path.read_bytes() != material:
                raise PipelineError("Demo hanya menerima teks sintetis bawaan")
    class NoExecution:
        def run(self, request):
            raise PipelineError("Demo ini tidak menjalankan kode")
    material = b"Soal: Jelaskan input, proses, dan keluaran perhitungan rata-rata. Data sampel: 70, 80, 90. Tidak ada hasil eksperimen yang diberikan."
    pipeline = Pipeline(Store("sqlite:///" + str((args.out / "demo.sqlite3").resolve())), args.out / "data",
                        FixtureProvider(), GeneratedTextScanner(), NoExecution())
    request = ProjectInput(metadata=Metadata(course="Dasar Pemrograman", title="Demo Pipeline Laporan Akademik",
        author_name="Mahasiswa Contoh", student_id="0000000000", lecturer="Dosen Contoh", study_program="Informatika",
        faculty="Fakultas Contoh", university="Institusi Contoh", year=2026))
    project = pipeline.store.create(request)
    pid = project["id"]
    pipeline.add_material(pid, "materi-demo.txt", material)
    planning = pipeline.request_job(pid, "plan")
    project = pipeline.run_job(pid, planning["id"])
    (args.out / "outline.json").write_text(json.dumps(project["outline"], ensure_ascii=False, indent=2), encoding="utf-8")
    # Simulated user acceptance is explicit and restricted to this synthetic demo.
    pipeline.approve(pid, project["outline_revision"], project["outline_hash"])
    writing = pipeline.request_job(pid, "write")
    project = pipeline.run_job(pid, writing["id"])
    for key in ("report", "quality"):
        (args.out / (key + ".json")).write_text(json.dumps(project[key], ensure_ascii=False, indent=2), encoding="utf-8")
    if args.render != "none":
        pipeline.export(pid, args.out / "rendered", format=args.render)
    print(json.dumps({"state": project["state"], "provider": "fixture", "execution_records": 0,
                      "approval": "simulated for built-in demo only", "output": str(args.out.resolve())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
