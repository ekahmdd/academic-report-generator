"""Build original test input; never represents an actual sandbox experiment."""
from pathlib import Path
import hashlib
import json
from PIL import Image, ImageDraw

HERE = Path(__file__).parent


def para(identifier, text):
    return {"id": identifier, "type": "paragraph", "inlines": [{"type": "text", "text": text}]}


def build():
    image = Image.new("RGB", (1000, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.text((35, 25), "DATA SAMPEL UNTUK PENGUJIAN RENDERER", fill="black", font_size=26)
    for i, (label, value) in enumerate([("A", 70), ("B", 80), ("C", 90)]):
        y = 90 + i * 80
        draw.text((35, y + 8), label, fill="black", font_size=24)
        draw.rectangle((90, y, 90 + value * 8, y + 42), fill="#587385")
        draw.text((105 + value * 8, y + 8), str(value), fill="black", font_size=24)
    image.save(HERE / "sample-data.png")
    code = "nilai = [70, 80, 90]\nrata_rata = sum(nilai) / len(nilai)\nprint(rata_rata)\n"
    data = {
        "schema_version": "1.0", "project_id": "demo-rata-rata",
        "metadata": {
            "report_type": "practicum", "course": "Dasar Pemrograman",
            "title": "Menghitung Rata-Rata dengan Python",
            "author_name": "Mahasiswa Contoh", "student_id": "0000000000",
            "lecturer": "Dosen Contoh", "study_program": "Program Studi Informatika",
            "faculty": "Fakultas Contoh", "university": "Institusi Contoh", "year": 2026
        },
        "options": {"language": "id", "citation_style": "APA", "length": "standard",
                    "split_mode": "single", "screenshot_placeholders": True, "include_source_code": True},
        "preset_ref": "academic-id-default@1", "outline_revision": 1,
        "preface": "Dokumen ini merupakan contoh orisinal untuk menguji penyusunan laporan. Identitas institusi dan penyusun adalah isian contoh. Nilai yang digunakan merupakan data sampel, bukan hasil pengukuran atau eksperimen mahasiswa.",
        "sections": [
            {"id": "intro", "role": "introduction", "title": "Pendahuluan", "blocks": [], "children": [
                {"id": "background", "role": "subsection", "title": "Latar Belakang", "blocks": [para("p-background", "Pengolahan sekumpulan nilai merupakan latihan dasar pemrograman. Perhitungan rata-rata digunakan dalam contoh ini untuk mempelajari daftar, penjumlahan, dan pembagian secara bertahap.")]},
                {"id": "problem", "role": "subsection", "title": "Rumusan Masalah", "blocks": [para("p-problem", "Bagaimana menyusun program untuk menghitung rata-rata tiga nilai dan menjelaskan hubungan antara input, proses, serta outputnya?")]},
                {"id": "purpose", "role": "subsection", "title": "Tujuan dan Manfaat", "blocks": [para("p-purpose", "Latihan bertujuan memahami alur perhitungan dan menyajikan kode secara terbaca. Contoh juga memperlihatkan cara membedakan data sampel, hasil eksekusi nyata, dan fixture pengujian renderer.")]}
            ]},
            {"id": "lab", "role": "practicum", "title": "Praktikum", "blocks": [], "children": [
                {"id": "question", "role": "subsection", "title": "Soal dan Data", "blocks": [
                    para("p-question", "Susun program Python yang menghitung rata-rata nilai 70, 80, dan 90. Ketiga nilai ditetapkan sebagai data sampel untuk contoh ini."),
                    {"id": "p-table-ref", "type": "paragraph", "inlines": [{"type": "text", "text": "Data contoh disajikan pada "}, {"type": "cross_reference", "target_id": "sample-table"}, {"type": "text", "text": "."}]},
                    {"id": "sample-table", "type": "table", "caption": "Nilai sampel untuk pengujian", "columns": ["Urutan", "Nilai"], "rows": [["1", "70"], ["2", "80"], ["3", "90"]]},
                    {"id": "p-figure-ref", "type": "paragraph", "inlines": [{"type": "text", "text": "Perbandingan nilai sampel divisualisasikan pada "}, {"type": "cross_reference", "target_id": "sample-figure"}, {"type": "text", "text": "."}]},
                    {"id": "sample-figure", "type": "figure", "asset_id": "sample-image", "caption": "Visualisasi data sampel, bukan hasil eksperimen", "alt_text": "Tiga batang menunjukkan nilai 70, 80, dan 90.", "width_cm": 12}
                ]},
                {"id": "implementation", "role": "subsection", "title": "Kode Program", "blocks": [
                    {"id": "p-citation", "type": "paragraph", "inlines": [{"type": "text", "text": "Dokumentasi fungsi bawaan Python dicantumkan sebagai bahan rujukan untuk ditinjau kembali "}, {"type": "citation", "source_ids": ["python-docs"]}, {"type": "text", "text": "."}]},
                    {"id": "average-code", "type": "code", "language": "python", "filename": "rata_rata.py", "code": code}
                ]},
                {"id": "result", "role": "subsection", "title": "Output dan Pembahasan", "blocks": [
                    {"id": "average-output", "type": "execution_output", "execution_id": "average-fixture", "evidence_refs": ["average-fixture"]},
                    para("p-explanation", "Jumlah data sampel adalah 240 dan banyaknya data adalah tiga. Secara aritmetis, hasil pembagiannya adalah 80. Nilai output di atas adalah fixture untuk pengujian tata letak; renderer tahap pertama tidak menjalankan kode."),
                    {"id": "p-placeholder-ref", "type": "paragraph", "inlines": [{"type": "text", "text": "Setelah program dijalankan dan diperiksa, pengguna dapat menempatkan bukti tangkapan layar pada "}, {"type": "cross_reference", "target_id": "output-screen"}, {"type": "text", "text": "."}]},
                    {"id": "output-screen", "type": "placeholder", "kind": "screenshot", "instructions": "Tempel tangkapan layar eksekusi yang benar-benar dilakukan.", "caption": "Ruang untuk bukti eksekusi pengguna", "height_cm": 3}
                ]}
            ]},
            {"id": "conclusion", "role": "conclusion", "title": "Kesimpulan", "blocks": [para("p-conclusion", "Contoh memperlihatkan struktur program perhitungan rata-rata dan hubungan data sampel dengan hasil aritmetis. Keberhasilan eksekusi belum dapat disimpulkan dari fixture renderer. Kode perlu dijalankan melalui sandbox pada tahap pipeline, lalu hasilnya ditinjau pengguna sebelum laporan dikumpulkan.")], "children": []}
        ],
        "sources": [{"id": "python-docs", "type": "webpage", "title": "Built-in Functions", "authors": [{"literal": "Python Software Foundation"}], "url": "https://docs.python.org/3/library/functions.html", "verification": "needs_verification", "verification_note": "Fixture sumber; halaman belum diverifikasi oleh pipeline tahap pertama."}],
        "assets": [{"id": "sample-image", "path": "sample-data.png", "media_type": "image/png", "sha256": hashlib.sha256((HERE / "sample-data.png").read_bytes()).hexdigest()}],
        "evidence": [],
        "execution_records": [{"id": "average-fixture", "code_block_id": "average-code", "code_sha256": hashlib.sha256(code.encode()).hexdigest(), "kind": "fixture", "status": "success", "exit_code": 0, "stdout": "80.0\n", "stderr": "", "duration_ms": 0}]
    }
    (HERE / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
