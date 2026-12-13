import os
import pytest
from test_pipeline import pipeline, project

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_REDIS"), reason="Real Redis required")


def test_rq_job_and_worker_preserve_approval_boundary(pipeline, project, monkeypatch, tmp_path):
    from redis import Redis
    from rq import SimpleWorker
    from academic_report.pipeline.runtime import RQQueue
    monkeypatch.setenv("DATABASE_URL", str(pipeline.store.engine.url))
    monkeypatch.setenv("REPORT_DATA_DIR", str(pipeline.root.parent))
    monkeypatch.setenv("LLM_MODE", "fixture")
    queue = RQQueue(os.environ["TEST_REDIS"])
    job = pipeline.request_job(project["id"], "plan")
    queue.enqueue(project["id"], job["id"])
    queue.enqueue(project["id"], job["id"])
    SimpleWorker([queue.queue], connection=queue.connection).work(burst=True)
    result = pipeline.store.get(project["id"])
    assert result["state"] == "planned"
    assert result["approval"] is None
    assert result["report"] is None
    assert result["jobs"][job["id"]]["status"] == "completed"
