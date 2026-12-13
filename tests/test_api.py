import pytest
from fastapi.testclient import TestClient
from academic_report.pipeline.api import create_app
from test_pipeline import pipeline, project, plan

TOKEN = "t" * 40


class Queue:
    def __init__(self):
        self.jobs = []
    def enqueue(self, pid, jid):
        self.jobs.append((pid, jid))


@pytest.fixture
def client(pipeline):
    return TestClient(create_app(pipeline, Queue(), TOKEN), headers={"Authorization": "Bearer " + TOKEN})


def test_auth_health_and_api_secret(pipeline):
    with pytest.raises(RuntimeError):
        create_app(pipeline, Queue(), "short")
    client = TestClient(create_app(pipeline, Queue(), TOKEN))
    assert client.get("/health").status_code == 200
    assert client.get("/openapi.json").status_code == 401
    assert client.get("/projects/missing").status_code == 401


def test_export_lists_and_downloads_source_archive(pipeline, project, client, monkeypatch):
    import zipfile
    from test_pipeline import approve
    current = plan(pipeline, project)
    approve(pipeline, current)
    writing = pipeline.request_job(project["id"], "write")
    pipeline.run_job(project["id"], writing["id"])
    def render_fixture(pid, destination):
        destination.mkdir(parents=True)
        (destination / "source").mkdir()
        (destination / "source" / "sample.py").write_text("print(80)", encoding="utf-8")
        (destination / "laporan.pdf").write_bytes(b"test renderer substitute")
    monkeypatch.setattr(pipeline, "export", render_fixture)
    response = client.post(f"/projects/{project['id']}/export")
    jid = response.json()["id"]
    result = pipeline.run_job(project["id"], jid)
    assert "source.zip" in result["jobs"][jid]["files"]
    response = client.get(f"/projects/{project['id']}/exports/{jid}/source.zip")
    import io
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read("sample.py") == b"print(80)"
    assert client.get(f"/projects/{project['id']}/exports/{jid}/report.json").status_code == 404


def test_api_plan_review_approve_write(pipeline, project, client):
    pid = project["id"]
    assert client.post(f"/projects/{pid}/write", json={}).status_code == 409
    response = client.post(f"/projects/{pid}/plan", json={})
    assert response.status_code == 202
    pipeline.run_job(pid, response.json()["id"])
    current = client.get(f"/projects/{pid}").json()
    assert current["approval"] is None
    assert client.post(f"/projects/{pid}/approve", json={"outline_revision": current["outline_revision"], "outline_hash": "stale"}).status_code == 409
    response = client.post(f"/projects/{pid}/approve", json={"outline_revision": current["outline_revision"], "outline_hash": current["outline_hash"]})
    assert response.status_code == 200
    writing = client.post(f"/projects/{pid}/write", json={})
    pipeline.run_job(pid, writing.json()["id"])
    response = client.get(f"/projects/{pid}/report")
    assert response.status_code == 200
    assert response.json()["quality"]["draft"] is True


def test_upload_route_and_invalid_types(project, client):
    pid = project["id"]
    response = client.post(f"/projects/{pid}/materials", files={"file": ("notes.txt", b"Catatan tambahan yang orisinal.", "text/plain")})
    assert response.status_code == 201
    assert response.json()["material_revision"] == 2
    response = client.post(f"/projects/{pid}/materials", files={"file": ("notes.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 422


def test_missing_project_is_404(client):
    assert client.get("/projects/does-not-exist").status_code == 404


def test_report_is_not_available_before_write(project, client):
    assert client.get(f"/projects/{project['id']}/report").status_code == 409


def test_queue_outage_can_be_retried(pipeline, project):
    class OfflineQueue:
        def enqueue(self, pid, jid):
            raise OSError("unavailable")
    client = TestClient(create_app(pipeline, OfflineQueue(), TOKEN), headers={"Authorization": "Bearer " + TOKEN})
    assert client.post(f"/projects/{project['id']}/plan", json={}).status_code == 503
    assert pipeline.store.get(project["id"])["state"] == "failed"
    assert pipeline.request_job(project["id"], "plan")["status"] == "queued"


def test_rate_limit_and_request_size(pipeline, project):
    client = TestClient(create_app(pipeline, Queue(), TOKEN), headers={"Authorization": "Bearer " + TOKEN})
    assert client.post("/projects", content=b"{}", headers={"Content-Length": str(30 * 1024 * 1024)}).status_code == 413
    statuses = [client.get(f"/projects/{project['id']}").status_code for _ in range(61)]
    assert 429 in statuses


def test_delete_removes_project_and_files(pipeline, project, client):
    root = pipeline.directory(project["id"])
    assert root.exists()
    assert client.delete(f"/projects/{project['id']}").status_code == 204
    assert not root.exists()
    assert client.get(f"/projects/{project['id']}").status_code == 404


def test_openapi_has_documented_workflow(client):
    result = client.get("/openapi.json")
    assert result.status_code == 200
    paths = result.json()["paths"]
    assert "/projects/{pid}/approve" in paths
    assert "/projects/{pid}/exports/{jid}/{filename}" in paths
