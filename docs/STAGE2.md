# Pipeline dan API tahap 2

Pipeline menerima PDF teks, DOCX, TXT, Python, PNG/JPEG. Materi dipindai ClamAV sebelum parser subprocess membacanya. Gambar dapat diproses dengan Tesseract; PDF hasil pemindaian tanpa teks belum otomatis di-OCR. Batas unggahan 20 MB/file, 100 MB/proyek, dan 20 file/proyek.

```mermaid
flowchart LR
 A[Unggahan] --> B[Antivirus dan ekstraksi]
 B --> C[Antrean perencanaan]
 C --> D[Outline dan bukti]
 D --> E[Persetujuan revisi dan hash]
 E --> F[Runner kode terisolasi]
 F --> G[Penulisan JSON per bagian]
 G --> H[Validasi dan kemiripan]
 H --> I[Antrean ekspor DOCX dan PDF]
```

Persetujuan menjadi tidak berlaku setelah materi atau outline berubah. Job memakai kunci idempotensi dan checkpoint per bagian. Permintaan ulang job gagal membuat job baru; checkpoint yang masih sesuai dipakai kembali. Batas panggilan LLM 24 per proyek. Endpoint recovery menandai job macet setelah batas waktu worker; ini tidak menjalankan ulang job secara otomatis.

## Demo tanpa layanan eksternal

```sh
python -m pip install -e '.[test,pipeline]'
academic-pipeline demo --out hasil/demo
python -m pytest -q
```

Demo hanya menerima teks sintetis bawaan, memakai FixtureProvider, dan mensimulasikan persetujuan pengguna secara eksplisit. Demo menghasilkan outline.json, report.json, quality.json, dan basis data lokal. Tidak ada kode yang dieksekusi. Tambahkan `--render both` jika LibreOffice dan font tersedia; `--render docx` menghasilkan DOCX mentah dengan field belum diperbarui.

## Layanan lokal melalui Docker Compose

1. Salin `.env.example` ke `.env`. Buat nilai berbeda untuk REPORT_API_TOKEN dan RUNNER_TOKEN (minimal 32 karakter), serta POSTGRES_PASSWORD. Gunakan `python -c "import secrets; print(secrets.token_hex(32))"` untuk tiap nilai. Jangan commit `.env`.
2. Isi OPENAI_API_KEY dan OPENAI_MODEL dengan model yang mendukung JSON Schema strict. Untuk simulasi gunakan LLM_MODE=fixture; antivirus dan runner tetap nyata dalam mode ini.
3. Letakkan font Times New Roman dan Courier New yang berlisensi di folder `fonts/`, atau pilih preset dengan font yang tersedia. Periksa font dalam worker dengan `docker compose exec worker fc-list` sebelum ekspor.
4. Jalankan `docker pull python:3.12-slim`, lalu `docker compose up --build -d`. Tunggu ClamAV selesai menyiapkan basis data; selama belum siap, unggahan ditolak.
5. API tersedia hanya pada localhost:8000. Gunakan header `Authorization: Bearer <REPORT_API_TOKEN>`. OpenAPI tersedia di `/openapi.json` dengan autentikasi; `/health` hanya mengecek proses API, bukan kesiapan semua dependensi.

Runner adalah komponen tepercaya dengan akses Docker socket. Jalankan keseluruhan stack pengembangan pada mesin/VM khusus, bukan host bersama yang menyimpan rahasia. Kode pengguna berjalan dalam container non-root, tanpa jaringan, root filesystem read-only, batas memori/CPU/proses/waktu/output, dan image digest tercatat. Tidak ada fallback eksekusi pada host. Bahasa runner MVP baru Python; input interaktif dibatasi stdin yang diberikan. Container bukan batas isolasi setara VM untuk layanan publik multitenant.

## Urutan API

| Metode dan rute | Isi atau hasil |
| --- | --- |
| POST /projects | JSON ProjectInput: metadata, options, preset opsional |
| POST /projects/{id}/materials | multipart field `file` |
| POST /projects/{id}/plan | `{"allow_external_llm":true}` untuk provider live |
| GET /projects/{id}/jobs/{job} | Status job, polling sampai completed/failed |
| GET /projects/{id} | Outline, revision, hash, dan status |
| PUT /projects/{id}/outline | `expected_revision` dan `outline` lengkap |
| POST /projects/{id}/approve | `outline_revision` dan `outline_hash` dari proyek terbaru |
| POST /projects/{id}/write | `{"allow_external_llm":true}` untuk provider live |
| GET /projects/{id}/report | Report JSON dan quality check |
| POST /projects/{id}/export | Job ekspor DOCX/PDF, tunggu completed |
| GET /projects/{id}/exports/{job}/{filename} | Unduhan berkas yang terdaftar dalam job |
| POST /projects/{id}/recover | Tandai job yang melewati batas sebagai gagal |
| DELETE /projects/{id} | Hapus proyek dan berkas; ditolak saat job aktif |

Gunakan metadata dari `examples/report.json` untuk membuat ProjectInput. Kontrak pipeline ada di `src/academic_report/pipeline/contracts.py`; JSON Schema laporan dan preset tetap berada di `schemas/`. Tes `tests/test_api.py` memberikan contoh request end-to-end yang dapat dijalankan.

## Kejujuran, privasi, dan batas implementasi

- LLM hanya menerima judul, materi/bukti yang relevan, dan instruksi penulisan; metadata identitas tidak sengaja disertakan dalam payload. Identitas yang ada di materi tetap dapat terkirim. Pengiriman ke LLM memerlukan allow_external_llm; `store:false` tidak menjanjikan penghapusan seluruh log penyedia.
- Referensi yang dibuat pipeline hanya menunjuk materi unggahan dengan checksum; metadata bibliografi ditandai perlu diverifikasi. Verifikasi publikasi eksternal dan pencarian referensi belum tersedia.
- ID bukti dan sumber divalidasi. Dukungan faktual setiap kalimat tetap memerlukan pemeriksaan manusia. Keluaran kode ditambahkan dari runner, bukan respons LLM.
- Kemiripan memakai irisan 5-gram terhadap unggahan, bukan pencarian plagiarisme di internet.
- Token tunggal dan rate limit per proses cocok untuk MVP lokal. Akun pengguna, izin per proyek, TLS gateway, rate limit terdistribusi, penyimpanan objek, retensi/backup terkelola, dan hardening multitenant masuk tahap lanjutan.
- PostgreSQL menyimpan state proyek; berkas ada di volume privat. SQLite digunakan untuk demo/tes. Preset JSON didukung; ekstraksi format otomatis dari contoh kampus belum tersedia.
- Log worker hanya ID proyek/job dan status. Endpoint unduhan memerlukan token. `.env`, data pengguna, dan font tidak dimasukkan ke repository.

## Verifikasi

Tes lokal mencakup renderer, validasi, API, persetujuan basi, unggahan invalid, antivirus gagal, anggaran LLM, checkpoint, dan respons LLM palsu melalui HTTP mock. Tes Docker dan Redis diberi syarat TEST_DOCKER/TEST_REDIS, sehingga hasil skip tidak dianggap pengujian integrasi berhasil. Workflow GitHub Actions menyediakan Docker dan Redis nyata. Integrasi LLM live belum diuji tanpa API key; tidak ada klaim telah menghasilkan tulisan dari model live.

Struktur tambahan: `pipeline/` berisi contracts, store, ingestion/parse_worker, llm, sandbox/runner_api, engine, quality, runtime, api, cli; `infra/Dockerfile` dan `compose.yaml` menjalankan layanan; `tests/test_*pipeline*`, `test_api.py`, `test_llm.py`, `test_sandbox_live.py`, dan `test_queue_live.py` memverifikasi tahap ini.
