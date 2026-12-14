# Automated Academic Report Generator — Tahap 3

Renderer DOCX/PDF dilengkapi pipeline terstruktur, API FastAPI, antrean Redis/RQ, penyimpanan PostgreSQL, pemeriksaan antivirus, dan runner Python dalam container. Antarmuka React berbahasa Indonesia menyediakan form bertahap, editor outline, pratinjau isi/PDF, dan unduhan. Outline harus disetujui sebelum penulisan.

Mulai dari [panduan tahap 2](docs/STAGE2.md). Mode demo memakai fixture yang diberi label; mode live memerlukan konfigurasi API LLM. Hasil laporan selalu draf yang wajib ditinjau.

Untuk UI, baca [panduan tahap 3](docs/STAGE3.md). `docker compose up --build -d` menyediakan web pada `http://localhost:8080` setelah konfigurasi layanan dilengkapi.

Untuk penyiapan Windows, gunakan [panduan lokal](docs/LOCAL_SETUP.md) dan skrip PowerShell yang disediakan. Pengujian stack lokal mencakup antivirus, runner, font, antrean ekspor, dan PDF nyata dengan prosa simulasi.

## Contoh keluaran

- [Laporan lengkap — PDF](examples/rendered/single/laporan.pdf) dan [DOCX](examples/rendered/single/laporan.docx)
- [Pendahuluan terpisah — PDF](examples/rendered/split/pendahuluan.pdf) dan [DOCX](examples/rendered/split/pendahuluan.docx)
- [Praktikum terpisah — PDF](examples/rendered/split/praktikum.pdf) dan [DOCX](examples/rendered/split/praktikum.docx)

Contoh memakai identitas fiktif, data sampel, dan output fixture yang diberi label. Lihat [catatan verifikasi](VERIFICATION.md) untuk hasil 38 tes dan batasan tahap ini.

## Menjalankan

Prasyarat: Python 3.11+, LibreOffice, dan font Times New Roman yang tersedia secara sah. Di Linux, sediakan juga Courier New atau ubah preset secara eksplisit ke font yang tersedia. Jangan membiarkan substitusi font menjadi keputusan implisit.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
$env:LIBREOFFICE_BIN = "C:\path\LibreOffice\program\soffice.com"
academic-report render examples/report.json --out hasil/revisi-1
academic-report render examples/report.json --out hasil/revisi-2 --split
```

Pada Linux, gunakan executable `soffice` melalui PATH atau `LIBREOFFICE_BIN`, serta Python sistem dengan paket `python3-uno`. Atur `UNO_PYTHON` jika interpreter UNO berada di lokasi lain. Pada macOS, sediakan interpreter Python yang kompatibel dengan UNO dan atur kedua variabel tersebut; lingkungan macOS belum diuji. Windows memakai Python UNO yang disertakan LibreOffice. Pilih `soffice.com` pada Windows bila tersedia.

Untuk DOCX mentah tanpa konverter:

```powershell
academic-report render examples/report.json --out hasil/docx-mentah --format docx
```

Mode tersebut menandai `fields_updated: false`; daftar isi belum siap diserahkan. Ekspor default `both` memperbarui field melalui LibreOffice, menyimpan DOCX hasil pembaruan, dan mengekspor PDF dari dokumen yang sama. Perubahan manual setelah ekspor memerlukan render ulang.

Direktori tujuan harus kosong. Ini mencegah PDF revisi lama tercampur dengan DOCX baru. Gagal konversi tidak diperlakukan sebagai ekspor berhasil.

## Kontrak dan preset

- `schemas/report.schema.json`: JSON Schema lengkap, dihasilkan dari model Pydantic.
- `schemas/preset.schema.json`: kontrak konfigurasi format.
- `schemas/default.preset.json`: preset umum A4, margin 4/3/3/3 cm, Times New Roman 12 pt, spasi 1,5.
- `examples/report.json`: contoh orisinal dengan data sampel dan output fixture.

```powershell
academic-report schemas --out schemas
academic-report render examples/report.json --preset schemas/default.preset.json --out hasil/custom
```

Kontrak implementasi meratakan `payload` menjadi atribut blok bertipe untuk validasi yang lebih ketat. Tidak ada string HTML bebas dari pengguna. ID stabil digunakan untuk sitasi, gambar, tabel, dan output; nomor tampilan dihitung renderer. Persetujuan outline nantinya disimpan oleh backend, bukan diberikan oleh model.

Input gambar harus berada di dalam direktori contoh/input, sesuai MIME PNG/JPEG dan checksum SHA-256. Path absolut, traversal, berkas berlebih, serta gambar rusak ditolak. Ini adalah penjagaan renderer, **bukan pengganti antivirus dan karantina unggahan web** pada tahap selanjutnya.

## Kemampuan renderer

- Sampul, logo opsional, lembar pengesahan opsional, kata pengantar, daftar isi, daftar gambar/tabel.
- Section terpisah: sampul tanpa nomor, bagian awal romawi kecil, isi mulai angka 1.
- Heading Word asli dengan penomoran bertingkat; maksimal tiga tingkat.
- Daftar isi berbasis outline dan field PAGEREF yang diperbarui otomatis. Setelah menambah bagian secara manual di Word, jalankan renderer ulang untuk membangun ulang daftar isi.
- Caption dan referensi silang deterministik, dengan penomoran berurutan atau per bab. Penomoran caption dihitung saat render, bukan field SEQ yang mengikuti suntingan manual.
- Gambar dengan alt text, tabel dengan header berulang, ruang screenshot, blok kode abu-abu, ekspor file kode.
- Sitasi APA dan IEEE melalui CSL, termasuk penanda sumber yang perlu diverifikasi. Italic dan bold dari CSL dipertahankan sebagai formatting Word.
- Daftar pustaka hanya berisi sumber yang disitasi pada dokumen tersebut. APA mengurutkan sesuai CSL; IEEE mengikuti urutan kemunculan.
- Pemisahan Pendahuluan/Praktikum dengan sampul, nomor halaman, dan daftar pustaka masing-masing. Referensi lintas file ditolak secara eksplisit; pindahkan referensi atau gunakan satu dokumen.
- Keluaran menyertakan JSON laporan, snapshot preset, checksum artefak, dan peringatan.

Tidak mengarang data: output hanya dibaca dari `execution_records`, harus terkait kode dengan hash yang cocok. Stage 1 menganggap JSON sebagai input lokal tepercaya; jenis `sandbox` pada JSON **bukan bukti kriptografis** bahwa kode telah dijalankan. Pada tahap 2, hanya runner backend yang boleh menulis rekaman tersebut. Sumber `verified` memerlukan catatan dan waktu pemeriksaan; renderer sendiri tidak memverifikasi situs.

## Pengujian

```powershell
python -m pytest -q
```

Tes meliputi skema, preset, integritas rujukan, hash kode, traversal path, caption yang belum dirujuk, pemisahan file, penomoran Word, gaya sitasi, dan ekspor kode. Tes konversi nyata dijalankan bila `LIBREOFFICE_BIN` diatur; jika tidak tersedia, tes tersebut ditandai skip, bukan diklaim lulus.

Untuk memeriksa tampilan PDF dengan Poppler:

```powershell
pdftoppm -scale-to 1600 -png hasil/revisi-1/laporan.pdf work/page
```

Periksa semua halaman, terutama nomor daftar isi, tabel lintas halaman, gambar, dan footer. Test teks/OOXML tidak menggantikan pemeriksaan visual.

## Struktur

```text
src/academic_report/
  models.py       Kontrak bertipe dan konfigurasi preset
  validation.py   Integritas data, bukti, aset, dan referensi
  citations.py    Adapter CSL
  renderer.py     Renderer DOCX deterministik
  conversion.py   Pembaruan field dan ekspor PDF
  cli.py          Antarmuka perintah serta manifest
schemas/          Skema dan preset yang dapat dikonfigurasi
examples/         Input, generator data contoh, dan gambar orisinal
tests/            Tes unit dan integrasi LibreOffice
```

## Batasan dan tahap berikutnya

Format preset tahap 1 memakai A4 dan susunan yang dikonfigurasi. Persamaan matematika native, pengenalan otomatis template kampus, penggabungan override bertingkat melalui UI, serta preset institusi belum tersedia. Pilihan bahasa mengubah label renderer; tidak menerjemahkan isi JSON. Panjang laporan dikonsumsi pipeline tahap 2, tidak dipaksakan lewat pemotongan teks renderer.

Konverter memakai profil LibreOffice sementara dan koneksi UNO melalui pipe lokal dengan nama acak untuk memperbarui field. Tidak ada port TCP atau macro executable. Profil ini tidak menggunakan profil desktop pengguna. Hanya DOCX yang dihasilkan renderer yang boleh dikirim ke fungsi konversi. Dokumen sumber dibuka dengan eksekusi macro dinonaktifkan. Timeout dan direktori kerja terpisah mengurangi konflik; ini belum merupakan sandbox dokumen untuk layanan publik.

Tahap berikutnya: ekstraksi dan karantina, penyimpanan proyek/revisi, persetujuan outline, structured output LLM, sandbox Python, dan pemeriksaan bukti. Setelah pipeline teruji, bangun Next.js untuk wizard, outline, pratinjau, serta unduhan.
