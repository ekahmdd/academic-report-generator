import os
import pytest
from academic_report.pipeline.sandbox import DockerSandbox, CodeRun

pytestmark = pytest.mark.skipif(os.environ.get("TEST_DOCKER") != "1", reason="Real Docker daemon required")


def test_real_average_and_nonroot():
    result = DockerSandbox().run(CodeRun(code="import os\nprint(os.getuid())\nprint(sum([70,80,90])/3)"))
    assert result["stdout"] == "65534\n80.0\n"
    assert result["status"] == "success"
    assert result["image_digest"].startswith("sha256:")


def test_syntax_error_is_actual_stderr():
    result = DockerSandbox().run(CodeRun(code="print("))
    assert result["status"] == "error"
    assert "SyntaxError" in result["stderr"]


def test_network_and_root_filesystem_are_blocked():
    code = """import socket
try:
    socket.create_connection(('1.1.1.1',80),timeout=1)
except OSError:
    print('network blocked')
try:
    open('/outside.txt','w').write('no')
except OSError:
    print('filesystem blocked')
"""
    result = DockerSandbox().run(CodeRun(code=code))
    assert result["stdout"] == "network blocked\nfilesystem blocked\n"


def test_timeout_is_recorded():
    result = DockerSandbox(timeout=2).run(CodeRun(code="import time\ntime.sleep(60)"))
    assert result["status"] == "timeout"


def test_output_limit_is_enforced():
    result = DockerSandbox(output_limit=2048).run(CodeRun(code="while True: print('x'*1000,flush=True)"))
    assert result["status"] == "error"
    assert len(result["stdout"].encode()) <= 2048
    assert "dipotong" in result["stderr"]


def test_memory_is_bounded():
    result = DockerSandbox().run(CodeRun(code="data=bytearray(1024*1024*512)\nprint(len(data))"))
    assert result["status"] == "error"
