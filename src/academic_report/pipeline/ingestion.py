from __future__ import annotations
import hashlib
import json
import socket
import struct
import subprocess
import sys
import uuid
from pathlib import Path
from .contracts import Material, Chunk, PipelineError

MAX_FILE = 20 * 1024 * 1024
MAX_PROJECT = 100 * 1024 * 1024
EXTENSIONS = {".pdf": "pdf", ".docx": "docx", ".txt": "text", ".py": "python", ".png": "image", ".jpg": "image", ".jpeg": "image"}


class ClamScanner:
    def __init__(self, host="127.0.0.1", port=3310):
        self.host, self.port = host, port

    def scan(self, path):
        try:
            with socket.create_connection((self.host, self.port), timeout=20) as connection:
                connection.settimeout(30)
                connection.sendall(b"zINSTREAM\0")
                with Path(path).open("rb") as stream:
                    while chunk := stream.read(65536):
                        connection.sendall(struct.pack("!I", len(chunk)) + chunk)
                connection.sendall(struct.pack("!I", 0))
                result = bytearray()
                while b"\0" not in result and len(result) < 4096:
                    chunk = connection.recv(1024)
                    if not chunk:
                        break
                    result.extend(chunk)
                if bytes(result).rstrip(b"\0\n") != b"stream: OK":
                    raise PipelineError("Unggahan ditolak atau pemindaian antivirus tidak selesai")
        except OSError as exc:
            raise PipelineError("Antivirus tidak tersedia; unggahan ditolak") from exc


class Ingestor:
    def __init__(self, root: Path, scanner, parser_timeout=30):
        self.root, self.scanner, self.parser_timeout = Path(root).resolve(), scanner, parser_timeout
        self.root.mkdir(parents=True, exist_ok=True)

    def ingest(self, filename, content: bytes, used_bytes=0):
        extension = Path(filename).suffix.lower()
        if extension not in EXTENSIONS:
            raise PipelineError("Tipe file tidak didukung")
        if not content or len(content) > MAX_FILE or used_bytes + len(content) > MAX_PROJECT:
            raise PipelineError("Batas unggahan: 20 MB/file dan 100 MB/proyek")
        mid = "material-" + uuid.uuid4().hex[:16]
        quarantine = self.root / (mid + extension)
        quarantine.write_bytes(content)
        try:
            self.scanner.scan(quarantine)
            child = subprocess.run([sys.executable, str(Path(__file__).with_name("parse_worker.py")), str(quarantine), extension],
                                   capture_output=True, timeout=self.parser_timeout)
            if child.returncode:
                # Do not leak document contents or parser tracebacks to clients.
                raise PipelineError("File rusak, terlalu kompleks, atau tidak cocok dengan tipenya")
            parsed = json.loads(child.stdout)
            chunks = [Chunk(id=f"e-{mid}-{i}", source_id=mid, locator=c["locator"], text=c["text"])
                      for i, c in enumerate(parsed["chunks"], 1)]
            if not chunks:
                raise PipelineError("Tidak ditemukan teks; OCR diperlukan atau hasil OCR harus ditinjau")
            return Material(id=mid, filename=Path(filename.replace("\\", "/")).name, sha256=hashlib.sha256(content).hexdigest(),
                            size=len(content), kind=EXTENSIONS[extension], chunks=chunks, code=parsed.get("code"),
                            asset_path=quarantine.name if EXTENSIONS[extension] == "image" else None,
                            warnings=parsed.get("warnings", []))
        except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            quarantine.unlink(missing_ok=True)
            raise PipelineError("Ekstraksi melewati batas waktu atau menghasilkan data tidak valid") from exc
        except Exception:
            quarantine.unlink(missing_ok=True)
            raise
