from __future__ import annotations
import hashlib
import json
import os
import subprocess
import threading
import time
import uuid
from pydantic import Field
from academic_report.models import StrictModel
from .contracts import PipelineError


class CodeRun(StrictModel):
    code: str = Field(min_length=1, max_length=100000)
    stdin: str = Field(default="", max_length=16000)


BOOTSTRAP = '''import sys,json,io
p=json.load(sys.stdin)
sys.stdin=io.StringIO(p["stdin"])
exec(compile(p["code"], "<uploaded>", "exec"), {"__name__":"__main__"})
'''


class DockerSandbox:
    """Only the dedicated runner service may instantiate this class."""
    def __init__(self, image="python:3.12-slim", timeout=10, output_limit=1024 * 1024, docker="docker"):
        self.image, self.timeout, self.output_limit, self.docker = image, timeout, output_limit, docker

    def command(self, *arguments, **kwargs):
        try:
            return subprocess.run([self.docker, *arguments], capture_output=True, timeout=30, **kwargs)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PipelineError("Docker runner tidak tersedia; eksekusi host tidak diizinkan") from exc

    def run(self, request: CodeRun):
        inspection = self.command("image", "inspect", self.image, "--format", "{{.Id}}")
        image = inspection.stdout.decode().strip()
        if inspection.returncode or not image.startswith("sha256:"):
            raise PipelineError("Image sandbox belum tersedia; administrator harus menarik image terlebih dahulu")
        name = "academic-run-" + uuid.uuid4().hex
        created = self.command("create", "--name", name, "--pull=never", "-i", "--network=none", "--read-only",
                               "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges:true",
                               "--memory=256m", "--memory-swap=256m", "--cpus=1", "--pids-limit=32",
                               "--ulimit=nofile=64:64", "--tmpfs=/tmp:rw,noexec,nosuid,size=16m",
                               image, "python", "-I", "-B", "-c", BOOTSTRAP)
        if created.returncode:
            raise PipelineError("Container sandbox tidak dapat dibuat")
        start = time.monotonic()
        process = None
        exceeded = threading.Event()
        output = [bytearray(), bytearray()]
        def consume(stream, index):
            while data := stream.read(4096):
                available = self.output_limit - len(output[index])
                output[index].extend(data[:max(0, available)])
                if len(data) > available:
                    exceeded.set()
        try:
            process = subprocess.Popen([self.docker, "start", "-ai", name], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            threads = [threading.Thread(target=consume, args=(stream, i), daemon=True)
                       for i, stream in enumerate((process.stdout, process.stderr))]
            for thread in threads:
                thread.start()
            try:
                process.stdin.write(request.model_dump_json().encode())
                process.stdin.close()
            except BrokenPipeError:
                pass
            timed_out = False
            while process.poll() is None:
                if exceeded.is_set() or time.monotonic() - start > self.timeout:
                    timed_out = not exceeded.is_set()
                    self.command("kill", name)
                    break
                time.sleep(0.02)
            process.wait(timeout=10)
            for thread in threads:
                thread.join(timeout=5)
            state = self.command("inspect", name, "--format", "{{json .State}}")
            if state.returncode:
                raise PipelineError("Status eksekusi tidak dapat diverifikasi")
            state = json.loads(state.stdout)
            if state.get("Running") or state.get("Status") != "exited":
                raise PipelineError("Container belum selesai")
            exit_code = state["ExitCode"]
            status = "timeout" if timed_out else ("success" if exit_code == 0 and not exceeded.is_set() else "error")
            stderr = output[1].decode("utf-8", errors="replace")
            if exceeded.is_set():
                stderr += "\n[output dipotong: batas output terlampaui]"
                exit_code = exit_code or 1
            return {"status": status, "exit_code": exit_code, "stdout": output[0].decode("utf-8", errors="replace"),
                    "stderr": stderr, "duration_ms": int((time.monotonic() - start) * 1000), "image_digest": image,
                    "code_sha256": hashlib.sha256(request.code.encode()).hexdigest()}
        finally:
            self.command("rm", "-f", name)
            if process and process.poll() is None:
                process.kill()
                process.wait(timeout=5)


class RemoteSandbox:
    def __init__(self, url, token):
        self.url, self.token = url, token

    def run(self, request):
        import httpx
        if not self.token:
            raise PipelineError("Token runner belum dikonfigurasi")
        try:
            response = httpx.post(self.url.rstrip("/") + "/execute", json=request.model_dump(),
                                  headers={"Authorization": "Bearer " + self.token}, timeout=60)
            response.raise_for_status()
            result = response.json()
            if result.get("code_sha256") != hashlib.sha256(request.code.encode()).hexdigest():
                raise PipelineError("Hash hasil runner tidak cocok")
            return result
        except httpx.HTTPError as exc:
            raise PipelineError("Layanan sandbox tidak tersedia atau menolak eksekusi") from exc
