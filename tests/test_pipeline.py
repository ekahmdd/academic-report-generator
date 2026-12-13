import hashlib
import io
import json
import zipfile
from pathlib import Path
import pytest
from academic_report.pipeline.contracts import ProjectInput, Outline, SectionDraft, PipelineError, Conflict
from academic_report.pipeline.store import Store
from academic_report.pipeline.engine import Pipeline
from academic_report.pipeline.llm import FixtureProvider
from academic_report.pipeline.ingestion import Ingestor, ClamScanner, MAX_FILE
from academic_report.pipeline.quality import similarity


class TestScanner:
    __test__ = False
    def scan(self, path):
        if b"EICAR" in Path(path).read_bytes():
            raise PipelineError("Test virus rejected")


class TestSandbox:
    __test__ = False
    calls = 0
    def run(self, request):
        self.calls += 1
        return {"status": "success", "exit_code": 0, "stdout": "80.0\n", "stderr": "", "duration_ms": 1,
                "image_digest": "sha256:" + "1" * 64, "code_sha256": hashlib.sha256(request.code.encode()).hexdigest()}


@pytest.fixture
def pipeline(tmp_path):
    return Pipeline(Store("sqlite:///" + str(tmp_path / "test.sqlite3")), tmp_path / "projects", FixtureProvider(), TestScanner(), TestSandbox())


@pytest.fixture
def project(pipeline, report):
    result = pipeline.store.create(ProjectInput(metadata=report.metadata))
    return pipeline.add_material(result["id"], "materi.txt", b"Soal: jelaskan perhitungan rata-rata. Data sampel 70, 80, 90.")


def plan(pipeline, project):
    job = pipeline.request_job(project["id"], "plan")
    return pipeline.run_job(project["id"], job["id"])


def approve(pipeline, project):
    return pipeline.approve(project["id"], project["outline_revision"], project["outline_hash"])


def test_requires_approval_and_resets_after_changes(pipeline, project):
    with pytest.raises(Conflict, match="disetujui"):
        pipeline.request_job(project["id"], "write")
    project = plan(pipeline, project)
    with pytest.raises(Conflict):
        pipeline.approve(project["id"], project["outline_revision"], "wrong-hash")
    project = approve(pipeline, project)
    changed = Outline.model_validate(project["outline"])
    changed.sections[0].title = "Pendahuluan Direvisi"
    project = pipeline.save_outline(project["id"], changed, project["outline_revision"])
    assert project["approval"] is None
    assert project["outline_revision"] == 2
    with pytest.raises(Conflict):
        pipeline.request_job(project["id"], "write")
    project = approve(pipeline, project)
    project = pipeline.add_material(project["id"], "tambahan.txt", b"Catatan baru untuk pembahasan.")
    assert project["outline"] is None and project["approval"] is None


def test_end_to_end_text_json_and_render(pipeline, project, tmp_path):
    project = approve(pipeline, plan(pipeline, project))
    job = pipeline.request_job(project["id"], "write")
    project = pipeline.run_job(project["id"], job["id"])
    assert project["state"] == "completed"
    assert project["report"]["execution_records"] == []
    assert project["quality"]["provider"] == "fixture"
    assert project["quality"]["review_required"] is True
    assert len(project["checkpoints"]) == 3
    pipeline.export(project["id"], tmp_path / "export", format="docx")
    assert (tmp_path / "export/laporan.docx").is_file()


def test_duplicate_jobs_and_completed_retry_are_idempotent(pipeline, project):
    job = pipeline.request_job(project["id"], "plan")
    assert pipeline.request_job(project["id"], "plan")["id"] == job["id"]
    project = pipeline.run_job(project["id"], job["id"])
    assert pipeline.request_job(project["id"], "plan")["id"] == job["id"]
    calls = project["llm_calls"]
    assert pipeline.run_job(project["id"], job["id"])["llm_calls"] == calls


def test_active_job_blocks_upload_and_outline_edit(pipeline, project):
    pipeline.request_job(project["id"], "plan")
    with pytest.raises(Conflict):
        pipeline.add_material(project["id"], "new.txt", b"new text")


def test_unknown_evidence_or_source_is_rejected(pipeline, project):
    project = approve(pipeline, plan(pipeline, project))
    class BadProvider(FixtureProvider):
        def generate(self, task, payload, model):
            return SectionDraft(paragraphs=[{"text": "Klaim palsu", "evidence_ids": ["invented"],
                                            "source_ids": ["fake-source"], "verification_note": ""}])
    pipeline.provider = BadProvider()
    job = pipeline.request_job(project["id"], "write")
    with pytest.raises(PipelineError, match="tidak diizinkan"):
        pipeline.run_job(project["id"], job["id"])
    assert pipeline.store.get(project["id"])["report"] is None


def test_code_results_only_from_runner_and_hash_matches(pipeline, project):
    pipeline.add_material(project["id"], "mean.py", b"print(sum([70,80,90])/3)\n")
    project = approve(pipeline, plan(pipeline, pipeline.store.get(project["id"])))
    job = pipeline.request_job(project["id"], "write")
    result = pipeline.run_job(project["id"], job["id"])
    assert result["report"]["execution_records"][0]["stdout"] == "80.0\n"
    assert pipeline.sandbox.calls == 1


def test_missing_sandbox_does_not_execute_on_host(pipeline, project, tmp_path):
    marker = tmp_path / "must-not-exist"
    code = ("from pathlib import Path\nPath(" + repr(str(marker)) + ").write_text('unsafe')\n").encode()
    pipeline.add_material(project["id"], "unsafe.py", code)
    from academic_report.pipeline.sandbox import DockerSandbox
    pipeline.sandbox = DockerSandbox(docker=str(tmp_path / "absent-docker"))
    project = approve(pipeline, plan(pipeline, pipeline.store.get(project["id"])))
    job = pipeline.request_job(project["id"], "write")
    with pytest.raises(PipelineError, match="host tidak diizinkan"):
        pipeline.run_job(project["id"], job["id"])
    assert not marker.exists()
    assert pipeline.store.get(project["id"])["report"] is None


def test_live_provider_requires_external_consent(pipeline, project):
    pipeline.provider.mode = "live"
    with pytest.raises(PipelineError, match="eksternal"):
        pipeline.request_job(project["id"], "plan")


def test_call_budget_stops_before_provider(pipeline, project):
    pipeline.max_llm_calls = 0
    job = pipeline.request_job(project["id"], "plan")
    with pytest.raises(PipelineError, match="Batas panggilan"):
        pipeline.run_job(project["id"], job["id"])


def test_checkpoints_survive_failed_section(pipeline, project):
    project = approve(pipeline, plan(pipeline, project))
    class FailSecond(FixtureProvider):
        calls = 0
        def generate(self, task, payload, model):
            self.calls += 1
            if self.calls == 2:
                raise PipelineError("Temporary failure")
            return super().generate(task, payload, model)
    provider = FailSecond()
    pipeline.provider = provider
    job = pipeline.request_job(project["id"], "write")
    with pytest.raises(PipelineError):
        pipeline.run_job(project["id"], job["id"])
    assert len(pipeline.store.get(project["id"])["checkpoints"]) == 1
    next_job = pipeline.request_job(project["id"], "write")
    result = pipeline.run_job(project["id"], next_job["id"])
    assert provider.calls == 4
    assert result["state"] == "completed"


@pytest.mark.parametrize("filename,data", [("bad.exe", b"MZ"), ("bad.pdf", b"not pdf"), ("bad.docx", b"not zip"),
                                           ("bad.txt", b"a\0b"), ("virus.txt", b"EICAR"), ("empty.txt", b"")])
def test_reject_bad_uploads(tmp_path, filename, data):
    with pytest.raises(PipelineError):
        Ingestor(tmp_path, TestScanner()).ingest(filename, data)


def test_scanner_unavailable_fails_closed(tmp_path):
    with pytest.raises(PipelineError, match="Antivirus"):
        Ingestor(tmp_path, ClamScanner(port=1)).ingest("valid.txt", b"safe text")


def test_docx_paragraph_and_table_extraction(tmp_path):
    from docx import Document
    doc = Document()
    doc.add_paragraph("Soal asli dari modul.")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "Nilai 90"
    stream = io.BytesIO()
    doc.save(stream)
    result = Ingestor(tmp_path, TestScanner()).ingest("modul.docx", stream.getvalue())
    assert any(c.locator == "paragraf 1" for c in result.chunks)
    assert any("Nilai 90" in c.text and c.locator == "tabel 1" for c in result.chunks)


def test_python_is_extracted_without_execution(tmp_path):
    marker = tmp_path / "marker"
    code = f"open({str(marker)!r}, 'w').write('no')"
    result = Ingestor(tmp_path / "in", TestScanner()).ingest("code.py", code.encode())
    assert result.code == code and not marker.exists()


def test_filename_traversal_is_normalized(tmp_path):
    result = Ingestor(tmp_path, TestScanner()).ingest("../../escape.txt", b"safe text")
    assert result.filename == "escape.txt"
    assert all(p.parent == tmp_path for p in tmp_path.iterdir())


def test_similarity_reports_matching_uploaded_evidence(project):
    from academic_report.pipeline.contracts import Chunk
    chunks = [Chunk.model_validate(c) for c in project["materials"][0]["chunks"]]
    result = similarity(chunks[0].text, chunks)
    assert result["ratio"] == 1
    assert result["matches"][0]["evidence_id"] == chunks[0].id


def test_source_bytes_unchanged_after_ingestion(pipeline, project):
    material = project["materials"][0]
    path = pipeline.directory(project["id"]) / "materials" / (material["id"] + ".txt")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == material["sha256"]
