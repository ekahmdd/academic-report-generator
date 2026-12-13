"""Optimistic revisions work with SQLite for local use and PostgreSQL in Compose."""
import json
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, create_engine, select, update
from .contracts import Conflict, ProjectInput


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, url):
        self.engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
        metadata = MetaData()
        self.projects = Table("projects", metadata, Column("id", String(64), primary_key=True),
                              Column("version", Integer, nullable=False), Column("data", Text, nullable=False))
        metadata.create_all(self.engine)

    def create(self, request: ProjectInput):
        pid = "project-" + uuid.uuid4().hex
        data = {"id": pid, **request.model_dump(), "state": "empty", "materials": [], "material_revision": 0,
                "outline": None, "outline_revision": 0, "outline_hash": None, "approval": None,
                "jobs": {}, "checkpoints": {}, "executions": [], "report": None, "quality": None,
                "created_at": now(), "updated_at": now()}
        with self.engine.begin() as db:
            db.execute(self.projects.insert().values(id=pid, version=1, data=json.dumps(data)))
        return {**data, "version": 1}

    def get(self, pid):
        with self.engine.connect() as db:
            row = db.execute(select(self.projects).where(self.projects.c.id == pid)).mappings().first()
        if not row:
            raise KeyError(pid)
        return {**json.loads(row["data"]), "version": row["version"]}

    def mutate(self, pid, operation):
        # External work must happen outside operation. CAS prevents a stale job
        # from overriding a newer outline or another worker's claim.
        with self.engine.begin() as db:
            row = db.execute(select(self.projects).where(self.projects.c.id == pid)).mappings().first()
            if not row:
                raise KeyError(pid)
            data = json.loads(row["data"])
            operation(data)
            data["updated_at"] = now()
            result = db.execute(update(self.projects).where(self.projects.c.id == pid,
                                self.projects.c.version == row["version"]).values(version=row["version"] + 1, data=json.dumps(data)))
            if result.rowcount != 1:
                raise Conflict("Proyek berubah selama operasi; muat revisi terbaru")
        return {**data, "version": row["version"] + 1}

    def delete(self, pid):
        with self.engine.begin() as db:
            db.execute(self.projects.delete().where(self.projects.c.id == pid))
