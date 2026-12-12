"""Refresh generated DOCX fields and export PDF via an isolated LibreOffice UNO pipe."""
from __future__ import annotations
import os
import shutil
import signal
import subprocess
import tempfile
import uuid
from pathlib import Path


class ConversionError(RuntimeError):
    pass


def terminate(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


def convert(docx: Path, output_dir: Path, soffice: str | None = None, timeout=120):
    binary = soffice or os.environ.get("LIBREOFFICE_BIN") or shutil.which("soffice")
    if not binary or not Path(binary).is_file():
        raise ConversionError("LibreOffice tidak ditemukan. Atur LIBREOFFICE_BIN ke soffice.com/soffice.")
    candidates = [os.environ.get("UNO_PYTHON"), str(Path(binary).parent / "python.exe")]
    if os.name != "nt":
        candidates.append("/usr/bin/python3")
    uno_python = next((p for p in candidates if p and Path(p).is_file()), None)
    if not uno_python:
        raise ConversionError("Python UNO tidak ditemukan. Atur UNO_PYTHON ke Python yang dapat mengimpor uno.")
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".render-", dir=output_dir, ignore_cleanup_errors=True) as temporary:
        root = Path(temporary).resolve()
        profile = root / "profile"
        pipe = "academic_" + uuid.uuid4().hex
        command = [str(binary), "-env:UserInstallation=" + profile.as_uri(), "--headless", "--nologo",
                   "--nodefault", "--norestore", f"--accept=pipe,name={pipe};urp;StarOffice.ServiceManager"]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        server = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  creationflags=flags, start_new_session=os.name != "nt")
        new_docx, new_pdf = root / docx.name, root / (docx.stem + ".pdf")
        exporter = Path(__file__).with_name("uno_export.py")
        try:
            result = subprocess.run([uno_python, str(exporter), pipe, str(docx.resolve()), str(new_docx), str(new_pdf)],
                                    capture_output=True, timeout=timeout, creationflags=flags)
            if result.returncode:
                detail = (result.stdout + result.stderr).decode("utf-8", errors="replace")[-2000:]
                raise ConversionError("LibreOffice gagal memperbarui field/mengekspor PDF: " + detail)
            server.wait(timeout=20)
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("Konversi LibreOffice melewati batas waktu") from exc
        finally:
            terminate(server)
        if not new_pdf.is_file() or not new_docx.is_file() or new_pdf.stat().st_size < 100:
            raise ConversionError("Konverter tidak menghasilkan DOCX dan PDF lengkap")
        from pypdf import PdfReader
        reader = PdfReader(new_pdf)
        if not reader.pages:
            raise ConversionError("PDF kosong")
        for page in reader.pages:
            text = page.extract_text() or ""
            if "Reference source not found" in text or "Error! Bookmark not defined" in text:
                raise ConversionError("Rujukan halaman gagal diperbarui")
        final_docx, final_pdf = output_dir / docx.name, output_dir / new_pdf.name
        shutil.copy2(new_docx, final_docx)
        shutil.copy2(new_pdf, final_pdf)
        return final_docx, final_pdf
