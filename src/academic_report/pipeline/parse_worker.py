"""Parser subprocess. Never executes uploaded Python or embedded document macros."""
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path


def parse(path, extension):
    if os.name != "nt":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    data = path.read_bytes()
    chunks, warnings = [], []
    code = None
    if extension in (".txt", ".py"):
        text = data.decode("utf-8-sig")
        if "\0" in text or len(text) > 500000:
            raise ValueError("Binary text or over limit")
        if extension == ".py":
            code = text  # Syntax errors are reported later by the sandbox, not hidden here.
        chunks = [{"locator": f"karakter {start + 1}-{min(start + 8000, len(text))}", "text": text[start:start + 8000]}
                  for start in range(0, len(text), 8000) if text[start:start + 8000].strip()]
    elif extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF signature")
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > 200:
            raise ValueError("Encrypted or over limit")
        for i, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            if len(text) > 100000:
                raise ValueError("Page too large")
            if text.strip():
                chunks.append({"locator": f"halaman {i}", "text": text})
            else:
                warnings.append(f"Halaman {i} tidak memiliki teks; unggah gambar halaman untuk OCR")
    elif extension == ".docx":
        if not data.startswith(b"PK"):
            raise ValueError("Invalid DOCX signature")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(e.file_size for e in entries) > 50 * 1024 * 1024:
                raise ValueError("Archive expansion limit")
            if any("vbaproject" in e.filename.lower() for e in entries):
                raise ValueError("Macros rejected")
            if "word/document.xml" not in archive.namelist():
                raise ValueError("Not a Word document")
        from docx import Document
        doc = Document(io.BytesIO(data))
        for i, paragraph in enumerate(doc.paragraphs, 1):
            if paragraph.text.strip():
                chunks.append({"locator": f"paragraf {i}", "text": paragraph.text})
        for i, table in enumerate(doc.tables, 1):
            chunks.append({"locator": f"tabel {i}", "text": "\n".join(" | ".join(c.text for c in row.cells) for row in table.rows)})
    else:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            expected = "PNG" if extension == ".png" else "JPEG"
            if im.format != expected or im.width * im.height > 40_000_000:
                raise ValueError("Image format/size mismatch")
            im.verify()
        import shutil
        tesseract = os.environ.get("TESSERACT_BIN") or shutil.which("tesseract")
        text = ""
        if tesseract:
            result = subprocess.run([tesseract, str(path), "stdout", "-l", "ind+eng"], capture_output=True, timeout=20)
            if result.returncode == 0:
                text = result.stdout.decode("utf-8", errors="replace").strip()
        warnings.append("Gambar/OCR wajib diperiksa; teks OCR bukan bukti hasil eksekusi")
        chunks.append({"locator": "gambar (OCR)" if text else "gambar (belum ditranskripsi)",
                       "text": text or "[perlu diverifikasi] Gambar tersedia tetapi teks belum berhasil diekstrak."})
    if len(chunks) > 1000 or sum(len(c["text"]) for c in chunks) > 500000:
        raise ValueError("Document extraction exceeds limit")
    return {"chunks": chunks, "warnings": warnings, "code": code}


if __name__ == "__main__":
    print(json.dumps(parse(Path(sys.argv[1]), sys.argv[2]), ensure_ascii=False))
