import hmac
import os
import shutil
import threading
import time
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field
from academic_report.models import StrictModel
from .contracts import ProjectInput, Outline, Approval, PipelineError, Conflict
from .ingestion import MAX_FILE
from .runtime import build_pipeline, RQQueue


class PlanRequest(StrictModel):
    allow_external_llm: bool = False


class OutlineEdit(StrictModel):
    expected_revision: int = Field(ge=0)
    outline: Outline


class Guard:
    """Authenticate before reading multipart; bound bytes for chunked requests too."""
    def __init__(self, app, token, limit=60, max_body=MAX_FILE + 1024 * 1024):
        self.app, self.token, self.limit, self.max_body = app, token, limit, max_body
        self.window, self.count, self.lock = time.monotonic(), 0, threading.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == "/health":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode(errors="replace")
        if not hmac.compare_digest(authorization, "Bearer " + self.token):
            return await JSONResponse({"detail": "Token API diperlukan"}, status_code=401)(scope, receive, send)
        with self.lock:
            if time.monotonic() - self.window > 60:
                self.window, self.count = time.monotonic(), 0
            self.count += 1
            denied = self.count > self.limit
        if denied:
            return await JSONResponse({"detail": "Batas permintaan tercapai"}, status_code=429)(scope, receive, send)
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            length = self.max_body + 1
        if length > self.max_body:
            return await JSONResponse({"detail": "Unggahan terlalu besar"}, status_code=413)(scope, receive, send)
        consumed = 0
        async def bounded_receive():
            nonlocal consumed
            message = await receive()
            consumed += len(message.get("body", b""))
            if consumed > self.max_body:
                raise HTTPException(413, "Unggahan terlalu besar")
            return message
        await self.app(scope, bounded_receive, send)


def create_app(pipeline=None, queue=None, token=None):
    pipeline = pipeline or build_pipeline()
    queue = queue or RQQueue()
    token = token or os.environ.get("REPORT_API_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("REPORT_API_TOKEN minimal 32 karakter wajib diatur")
    app = FastAPI(title="Academic Report API", version="0.2.0", docs_url=None, redoc_url=None)
    app.add_middleware(Guard, token=token)

    @app.exception_handler(PipelineError)
    async def pipeline_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409 if isinstance(exc, Conflict) else 422)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Proyek atau job tidak ditemukan"}, status_code=404)

    @app.get("/health")
    def health():
        return {"status": "ok", "stage": 2}

    @app.post("/projects", status_code=201)
    def create(request: ProjectInput):
        return pipeline.store.create(request)

    @app.get("/projects/{pid}")
    def get(pid: str):
        return pipeline.store.get(pid)

    @app.post("/projects/{pid}/materials", status_code=201)
    def upload(pid: str, file: UploadFile = File(...)):
        data = file.file.read(MAX_FILE + 1)
        return pipeline.add_material(pid, file.filename or "upload.txt", data)

    def enqueue(pid, action, allow=False):
        job = pipeline.request_job(pid, action, allow)
        if job["status"] == "queued":
            try:
                queue.enqueue(pid, job["id"])
            except Exception:
                pipeline.fail_job(pid, job["id"], "Antrean tidak tersedia; coba ulang")
                raise HTTPException(503, "Antrean job tidak tersedia") from None
        return job

    @app.post("/projects/{pid}/plan", status_code=202)
    def plan(pid: str, request: PlanRequest):
        return enqueue(pid, "plan", request.allow_external_llm)

    @app.put("/projects/{pid}/outline")
    def edit(pid: str, request: OutlineEdit):
        return pipeline.save_outline(pid, request.outline, request.expected_revision)

    @app.post("/projects/{pid}/approve")
    def approve(pid: str, request: Approval):
        return pipeline.approve(pid, request.outline_revision, request.outline_hash)

    @app.post("/projects/{pid}/write", status_code=202)
    def write(pid: str, request: PlanRequest):
        return enqueue(pid, "write", request.allow_external_llm)

    @app.get("/projects/{pid}/jobs/{jid}")
    def job(pid: str, jid: str):
        return pipeline.store.get(pid)["jobs"][jid]

    @app.post("/projects/{pid}/recover")
    def recover(pid: str):
        return pipeline.recover(pid)

    @app.get("/projects/{pid}/report")
    def report(pid: str):
        result = pipeline.store.get(pid)
        if not result["report"]:
            raise HTTPException(409, "Laporan belum tersedia")
        return {"report": result["report"], "quality": result["quality"]}

    @app.post("/projects/{pid}/export", status_code=202)
    def export(pid: str):
        return enqueue(pid, "export")

    @app.get("/projects/{pid}/exports/{jid}/{filename}")
    def download(pid: str, jid: str, filename: str):
        job = pipeline.store.get(pid)["jobs"][jid]
        if job["status"] != "completed" or filename not in job.get("files", []):
            raise HTTPException(404, "Artefak tidak tersedia")
        path = pipeline.directory(pid) / "exports" / jid / filename
        return FileResponse(path, filename=filename)

    @app.delete("/projects/{pid}", status_code=204)
    def delete(pid: str):
        project = pipeline.store.get(pid)
        pipeline.idle(project)
        root = pipeline.directory(pid)
        if root.parent != pipeline.root:
            raise HTTPException(400, "Path proyek tidak valid")
        # Validated project root only; no client-supplied filesystem paths.
        shutil.rmtree(root)
        pipeline.store.delete(pid)

    return app
