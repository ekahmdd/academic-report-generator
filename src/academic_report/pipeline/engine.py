from __future__ import annotations
import hashlib
import json
import shutil
import time
import uuid
from pathlib import Path
from academic_report.models import (Report, Preset, Source, Author, Evidence, Section, Paragraph, TextInline,
    CitationInline, CodeBlock, ExecutionOutput, ExecutionRecord, Asset, Figure, CrossReference, Placeholder)
from academic_report.validation import validate_report
from .contracts import Material, Outline, SectionDraft, PipelineError, Conflict, digest
from .ingestion import Ingestor, MAX_PROJECT
from .quality import similarity
from .sandbox import CodeRun
from .store import now


class Pipeline:
    def __init__(self, store, root, provider, scanner, sandbox, max_llm_calls=24):
        self.store, self.root, self.provider = store, Path(root).resolve(), provider
        self.scanner, self.sandbox, self.max_llm_calls = scanner, sandbox, max_llm_calls
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, pid):
        # PID must be an existing database ID, never a filesystem path from a client.
        project = self.store.get(pid)
        path = (self.root / project["id"]).resolve()
        if not path.is_relative_to(self.root):
            raise PipelineError("ID proyek tidak valid")
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def idle(project):
        if any(j["status"] in ("queued", "running") for j in project["jobs"].values()):
            raise Conflict("Tunggu job aktif selesai sebelum mengubah proyek")

    @staticmethod
    def chunks(project):
        return [c for m in project["materials"] for c in Material.model_validate(m).chunks]

    def add_material(self, pid, filename, data):
        project = self.store.get(pid)
        self.idle(project)
        ingestor = Ingestor(self.directory(pid) / "materials", self.scanner)
        material = ingestor.ingest(filename, data, sum(m["size"] for m in project["materials"]))
        def add(p):
            self.idle(p)
            if sum(m["size"] for m in p["materials"]) + material.size > MAX_PROJECT:
                raise PipelineError("Kuota proyek terlampaui")
            if len(p["materials"]) >= 20:
                raise PipelineError("Maksimum 20 file per proyek")
            if any(m["sha256"] == material.sha256 for m in p["materials"]):
                raise Conflict("Materi yang sama sudah diunggah")
            p["materials"].append(material.model_dump())
            p["material_revision"] += 1
            p.update(outline=None, outline_hash=None, approval=None, state="extracted", report=None, quality=None,
                     checkpoints={}, executions=[])
        try:
            return self.store.mutate(pid, add)
        except Exception:
            (ingestor.root / (material.id + Path(material.filename).suffix.lower())).unlink(missing_ok=True)
            raise

    def check_outline(self, project, outline):
        allowed = {c.id for c in self.chunks(project)}
        preset = Preset.model_validate(project["preset"])
        roles = preset.structure.practicum if project["metadata"]["report_type"] == "practicum" else preset.structure.default
        if [s.role for s in outline.sections] != roles:
            raise PipelineError("Outline harus memuat seluruh bagian wajib dalam urutan preset")
        if len({s.id for s in outline.sections}) != len(outline.sections):
            raise PipelineError("ID bagian outline harus unik")
        if any(set(s.evidence_ids) - allowed for s in outline.sections):
            raise PipelineError("Outline merujuk bukti yang tidak tersedia")

    def save_outline(self, pid, outline, expected_revision):
        def save(p):
            self.idle(p)
            if p["outline_revision"] != expected_revision:
                raise Conflict("Revisi outline telah berubah")
            self.check_outline(p, outline)
            self.apply_outline(p, outline)
        return self.store.mutate(pid, save)

    @staticmethod
    def apply_outline(project, outline):
        project["outline_revision"] += 1
        project["outline"] = outline.model_dump()
        project["outline_hash"] = digest({"outline": project["outline"], "material_revision": project["material_revision"],
                                          "metadata": project["metadata"], "options": project["options"], "preset": project["preset"]})
        project.update(approval=None, state="planned", report=None, quality=None, checkpoints={}, executions=[])

    def approve(self, pid, revision, outline_hash):
        def approve(p):
            self.idle(p)
            if not p["outline"] or p["outline_revision"] != revision or p["outline_hash"] != outline_hash:
                raise Conflict("Persetujuan tidak cocok dengan revisi outline saat ini")
            p["approval"] = {"revision": revision, "hash": outline_hash, "approved_at": now(), "actor": "local-user"}
            p["state"] = "approved"
        return self.store.mutate(pid, approve)

    @staticmethod
    def require_approval(project):
        approval = project["approval"]
        if not approval or approval["revision"] != project["outline_revision"] or approval["hash"] != project["outline_hash"]:
            raise Conflict("Outline harus disetujui sebelum penulisan")

    def request_job(self, pid, action, allow_external=False):
        if action not in ("plan", "write", "export"):
            raise PipelineError("Jenis job tidak dikenal")
        if action != "export" and self.provider.mode == "live" and not allow_external:
            raise PipelineError("Persetujuan pengiriman materi ke LLM eksternal diperlukan")
        selected = []
        def create(p):
            if not p["materials"]:
                raise PipelineError("Unggah materi terlebih dahulu")
            if action in ("write", "export"):
                self.require_approval(p)
            if action == "export" and not p["report"]:
                raise Conflict("Laporan belum selesai")
            key = digest({"action": action, "materials": p["material_revision"], "outline": p["outline_hash"] if action != "plan" else None, "provider": self.provider.mode})
            existing = next((j for j in p["jobs"].values() if j["key"] == key and j["status"] in ("queued", "running", "completed")), None)
            if existing:
                selected.append(existing["id"])
                return
            self.idle(p)
            jid = "job-" + uuid.uuid4().hex
            p["jobs"][jid] = {"id": jid, "key": key, "action": action, "status": "queued", "created_at": now(),
                              "material_revision": p["material_revision"], "outline_hash": p["outline_hash"],
                              "allow_external": allow_external, "provider": self.provider.mode, "error": None, "created_epoch": time.time()}
            selected.append(jid)
        project = self.store.mutate(pid, create)
        return project["jobs"][selected[0]]

    def fail_job(self, pid, jid, message):
        def fail(p):
            job = p["jobs"][jid]
            if job["status"] in ("queued", "running"):
                job.update(status="failed", error=message, finished_at=now())
                p["state"] = "failed"
        return self.store.mutate(pid, fail)

    def recover(self, pid):
        def recover(p):
            for job in p["jobs"].values():
                if job["status"] in ("queued", "running") and time.time() - job.get("started_epoch", job.get("created_epoch", time.time())) > 1860:
                    job.update(status="failed", error="Job melewati masa eksekusi; dapat dicoba ulang")
                    p["state"] = "failed"
        return self.store.mutate(pid, recover)

    def generate(self, pid, jid, task, payload, model):
        def reserve(p):
            if p["jobs"][jid]["status"] != "running":
                raise Conflict("Job tidak lagi aktif")
            calls = p.get("llm_calls", 0)
            if calls >= self.max_llm_calls:
                raise PipelineError("Batas panggilan LLM proyek tercapai")
            p["llm_calls"] = calls + 1
        self.store.mutate(pid, reserve)
        return self.provider.generate(task, payload, model)

    def run_job(self, pid, jid):
        current = self.store.get(pid)["jobs"][jid]
        if current["status"] == "completed":
            return self.store.get(pid)
        def claim(p):
            job = p["jobs"][jid]
            if job["status"] != "queued":
                raise Conflict("Job sudah diambil worker atau tidak dapat dijalankan")
            if job["material_revision"] != p["material_revision"] or job["outline_hash"] != p["outline_hash"]:
                raise Conflict("Job berasal dari revisi lama")
            if job["provider"] != self.provider.mode or (job["action"] != "export" and self.provider.mode == "live" and not job["allow_external"]):
                raise Conflict("Konfigurasi provider tidak cocok dengan persetujuan job")
            if job["action"] == "write":
                self.require_approval(p)
            job.update(status="running", started_epoch=time.time(), started_at=now())
            p["state"] = {"plan": "planning", "write": "writing", "export": "rendering"}[job["action"]]
        project = self.store.mutate(pid, claim)
        try:
            if current["action"] == "export":
                destination = self.directory(pid) / "exports" / jid
                self.export(pid, destination)
                if (destination / "source").is_dir():
                    shutil.make_archive(str(destination / "source"), "zip", destination / "source")
                def finish_export(p):
                    self.active(p, jid)
                    p["state"] = "completed"
                    p["jobs"][jid].update(status="completed", finished_at=now(), files=[f.name for f in destination.iterdir() if f.suffix in (".pdf", ".docx", ".zip")])
                return self.store.mutate(pid, finish_export)
            if current["action"] == "plan":
                preset = Preset.model_validate(project["preset"])
                roles = preset.structure.practicum if project["metadata"]["report_type"] == "practicum" else preset.structure.default
                outline = self.generate(pid, jid, "plan_outline", {"title": project["metadata"]["title"],
                    "language": project["options"]["language"], "required_roles": roles,
                    "chunks": [c.model_dump() for c in self.chunks(project)]}, Outline)
                self.check_outline(project, outline)
                def finish(p):
                    self.active(p, jid)
                    self.apply_outline(p, outline)
                    p["jobs"][jid].update(status="completed", finished_at=now())
                return self.store.mutate(pid, finish)
            return self.write(pid, jid, project)
        except Exception as exc:
            safe = str(exc) if isinstance(exc, PipelineError) else "Job gagal; periksa konfigurasi atau kontrak data"
            self.fail_job(pid, jid, safe)
            raise

    @staticmethod
    def active(project, jid):
        if project["jobs"][jid]["status"] != "running":
            raise Conflict("Worker tidak lagi memiliki job ini")

    def write(self, pid, jid, project):
        materials = [Material.model_validate(m) for m in project["materials"]]
        chunks = self.chunks(project)
        chunk_map = {c.id: c for c in chunks}
        executions = [ExecutionRecord.model_validate(e) for e in project["executions"]]
        code_materials = [m for m in materials if m.kind == "python"]
        if len(code_materials) > 10:
            raise PipelineError("Maksimum 10 berkas Python per proyek")
        for material in code_materials:
            code_id = "code-" + material.id
            if any(e.code_block_id == code_id for e in executions):
                continue
            result = self.sandbox.run(CodeRun(code=material.code))
            record = ExecutionRecord(id="run-" + material.id, code_block_id=code_id, kind="sandbox", **result)
            if record.code_sha256 != hashlib.sha256(material.code.encode()).hexdigest():
                raise PipelineError("Hash hasil sandbox tidak cocok dengan kode")
            executions.append(record)
            def save_execution(p):
                self.active(p, jid)
                p["executions"] = [e.model_dump() for e in executions]
            self.store.mutate(pid, save_execution)
        sections = []
        for outline_section in Outline.model_validate(project["outline"]).sections:
            checkpoint = self.store.get(pid)["checkpoints"].get(outline_section.id)
            if checkpoint:
                draft = SectionDraft.model_validate(checkpoint)
            else:
                draft = self.generate(pid, jid, "write_section", {"section": outline_section.model_dump(),
                    "language": project["options"]["language"], "length": project["options"]["length"],
                    "chunks": [chunk_map[c].model_dump() for c in outline_section.evidence_ids],
                    "executions": [e.model_dump() for e in executions]}, SectionDraft)
            allowed_evidence = set(outline_section.evidence_ids) | {e.id for e in executions}
            allowed_sources = {chunk_map[c].source_id for c in outline_section.evidence_ids}
            blocks = []
            for i, paragraph in enumerate(draft.paragraphs, 1):
                if set(paragraph.evidence_ids) - allowed_evidence or set(paragraph.source_ids) - allowed_sources:
                    raise PipelineError("Penulisan merujuk sumber atau bukti yang tidak diizinkan")
                inlines = [TextInline(text=paragraph.text)]
                if paragraph.verification_note:
                    inlines.append(TextInline(text=" [perlu diverifikasi] " + paragraph.verification_note))
                if paragraph.source_ids:
                    inlines.append(TextInline(text=" "))
                    inlines.append(CitationInline(source_ids=paragraph.source_ids))
                blocks.append(Paragraph(id=f"paragraph-{digest(outline_section.id)[:12]}-{i}", inlines=inlines, evidence_refs=paragraph.evidence_ids))
            def save_checkpoint(p):
                self.active(p, jid)
                p["checkpoints"][outline_section.id] = draft.model_dump()
            self.store.mutate(pid, save_checkpoint)
            sections.append(Section(id=outline_section.id, role=outline_section.role, title=outline_section.title, blocks=blocks))
        target = next((s for s in sections if s.role in ("practicum", "results_discussion")), sections[-1])
        for material in code_materials:
            target.blocks.append(CodeBlock(id="code-" + material.id, filename=material.id + ".py", code=material.code,
                                           evidence_refs=[c.id for c in material.chunks]))
            target.blocks.append(ExecutionOutput(id="output-" + material.id, execution_id="run-" + material.id,
                                                evidence_refs=["run-" + material.id]))
        assets = []
        for material in materials:
            if material.kind == "image":
                aid, fid = "asset-" + material.id, "figure-" + material.id
                assets.append(Asset(id=aid, path=material.asset_path, sha256=material.sha256,
                                    media_type="image/png" if material.asset_path.endswith(".png") else "image/jpeg"))
                target.blocks.append(Paragraph(id="ref-" + material.id, inlines=[TextInline(text="Materi gambar unggahan ditampilkan pada "), CrossReference(target_id=fid), TextInline(text="; interpretasinya wajib ditinjau.")]))
                target.blocks.append(Figure(id=fid, asset_id=aid, caption="Materi unggahan: " + material.filename,
                                           alt_text="Gambar unggahan pengguna; bukan hasil eksekusi yang diverifikasi."))
        if project["options"]["screenshot_placeholders"] and code_materials:
            target.blocks.append(Paragraph(id="ref-screenshot", inlines=[TextInline(text="Bukti tangkapan layar dapat ditambahkan pada "), CrossReference(target_id="screenshot-slot"), TextInline(text=".")]))
            target.blocks.append(Placeholder(id="screenshot-slot", instructions="Tambahkan tangkapan layar eksekusi nyata setelah ditinjau.", caption="Bukti eksekusi pengguna"))
        sources = [Source(id=m.id, type="report", title=m.filename,
                    authors=[Author(literal="Materi unggahan; penulis belum diidentifikasi")], verification="needs_verification",
                    verification_note="Berkas tersedia dengan SHA-256 " + m.sha256 + "; metadata bibliografi perlu diperiksa.") for m in materials]
        report = Report(project_id=pid, metadata=project["metadata"], options=project["options"],
                        preset_ref=f"{project['preset']['id']}@{project['preset']['version']}", outline_revision=project["outline_revision"],
                        preface="Draf disusun dari materi unggahan. Pengguna wajib memeriksa sumber, penjelasan, dan hasil sebelum pengumpulan."
                                + (" Provider penulisan: DEMO FIXTURE." if self.provider.mode == "fixture" else ""),
                        sections=sections, sources=sources, assets=assets, execution_records=executions,
                        evidence=[Evidence(id=c.id, source_id=c.source_id, locator=c.locator, excerpt=c.text[:4000]) for c in chunks])
        warnings = validate_report(report, Preset.model_validate(project["preset"]), self.directory(pid) / "materials")
        prose = " ".join(p["text"] for checkpoint in self.store.get(pid)["checkpoints"].values() for p in checkpoint["paragraphs"])
        quality = {"warnings": warnings + [w for m in materials for w in m.warnings], "similarity": similarity(prose, chunks),
                   "provider": self.provider.mode, "draft": True, "review_required": True,
                   "claim_support": "ID bukti diperiksa; dukungan faktual setiap klaim tetap harus ditinjau manusia."}
        def finish(p):
            self.active(p, jid)
            self.require_approval(p)
            p.update(report=report.model_dump(), quality=quality, state="completed")
            p["jobs"][jid].update(status="completed", finished_at=now())
        return self.store.mutate(pid, finish)

    def export(self, pid, output, format="both", soffice=None):
        from academic_report.cli import main
        project = self.store.get(pid)
        if not project["report"]:
            raise Conflict("Laporan belum selesai")
        self.require_approval(project)
        input_path = self.directory(pid) / "report.json"
        preset_path = self.directory(pid) / "preset.json"
        input_path.write_text(json.dumps(project["report"], ensure_ascii=False), encoding="utf-8")
        preset_path.write_text(json.dumps(project["preset"], ensure_ascii=False), encoding="utf-8")
        args = ["render", str(input_path), "--preset", str(preset_path), "--assets", str(self.directory(pid) / "materials"),
                "--out", str(output), "--format", format]
        if soffice:
            args.extend(["--soffice", soffice])
        if main(args):
            raise PipelineError("Render gagal; lihat konfigurasi konverter/font")
        return Path(output)
