import os
import threading
from fastapi import FastAPI, HTTPException
from .api import Guard
from .sandbox import CodeRun, DockerSandbox
from .contracts import PipelineError


def create_app():
    token = os.environ.get("RUNNER_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("RUNNER_TOKEN minimal 32 karakter wajib diatur")
    app = FastAPI(title="Isolated Python Runner", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Guard, token=token, limit=30, max_body=500000)
    semaphore = threading.BoundedSemaphore(2)
    sandbox = DockerSandbox(os.environ.get("SANDBOX_IMAGE", "python:3.12-slim"))

    @app.post("/execute")
    def execute(request: CodeRun):
        if not semaphore.acquire(blocking=False):
            raise HTTPException(429, "Runner sedang penuh")
        try:
            return sandbox.run(request)
        except PipelineError as exc:
            raise HTTPException(503, str(exc)) from None
        finally:
            semaphore.release()
    return app
