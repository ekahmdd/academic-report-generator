import os
from pathlib import Path
from .store import Store
from .engine import Pipeline
from .ingestion import ClamScanner
from .llm import FixtureProvider, OpenAIProvider
from .sandbox import RemoteSandbox


def build_pipeline():
    root = Path(os.environ.get("REPORT_DATA_DIR", "data")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    url = os.environ.get("DATABASE_URL", "sqlite:///" + str(root / "projects.sqlite3"))
    mode = os.environ.get("LLM_MODE", "live")
    if mode not in ("live", "fixture"):
        raise RuntimeError("LLM_MODE harus live atau fixture")
    return Pipeline(Store(url), root / "projects", FixtureProvider() if mode == "fixture" else OpenAIProvider(),
                    ClamScanner(os.environ.get("CLAMD_HOST", "127.0.0.1"), int(os.environ.get("CLAMD_PORT", "3310"))),
                    RemoteSandbox(os.environ.get("RUNNER_URL", "http://127.0.0.1:8090"), os.environ.get("RUNNER_TOKEN", "")))


class RQQueue:
    def __init__(self, url=None):
        from redis import Redis
        from rq import Queue
        self.connection = Redis.from_url(url or os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
                                        socket_connect_timeout=5, socket_timeout=5)
        self.queue = Queue("reports", connection=self.connection, default_timeout=1800)

    def enqueue(self, pid, jid):
        if self.queue.fetch_job(jid) is None:
            self.queue.enqueue("academic_report.pipeline.runtime.execute_job", pid, jid, job_id=jid,
                               job_timeout=1800, result_ttl=86400, failure_ttl=86400)


def execute_job(pid, jid):
    import logging
    pipeline = build_pipeline()
    logging.info("report_job_started project=%s job=%s", pid, jid)
    try:
        result = pipeline.run_job(pid, jid)
        logging.info("report_job_finished project=%s job=%s state=%s", pid, jid, result["state"])
        return {"project_id": pid, "job_id": jid, "state": result["state"]}
    except Exception:
        # Avoid putting source text, prompts, tokens, or provider responses in RQ tracebacks.
        logging.error("report_job_failed project=%s job=%s", pid, jid)
        raise RuntimeError("Job gagal; lihat status proyek untuk pesan teredaksi") from None
