# Menjalankan di Windows

Prasyarat: Docker Desktop dengan backend WSL 2, font Windows yang tersedia secara sah, dan OpenAI API key dengan kredit API untuk penulisan live.

Dari PowerShell pada folder proyek:

```powershell
.\Siapkan-Lokal.ps1
.\Mulai-Aplikasi.ps1
```

Siapkan-Lokal membuat token internal acak hanya jika `.env` belum ada, membatasi izin file, dan menyalin delapan font Times New Roman/Courier New ke folder `fonts/` untuk dipasang ke worker. Jangan bagikan folder font Windows. `.env` dan `fonts/` diabaikan Git serta konteks build Docker.

Gunakan alur aman plugin OpenAI Developers untuk membuat dan menyimpan API key ke `.env`. Untuk kunci yang sudah dimiliki, `Isi-API-Key.ps1` menerima input tersembunyi secara lokal. Jangan mengirim kunci lewat chat, issue, atau PR. OPENAI_MODEL harus menunjuk model yang tersedia pada akun Anda dan mendukung JSON Schema strict; model dapat diubah di `.env`.

Setelah konfigurasi berubah, jalankan ulang Mulai-Aplikasi agar Compose memperbarui environment container. Buka http://localhost:8080. Jalankan `Salin-Token-Akses.ps1` untuk menyalin REPORT_API_TOKEN lalu tempel ke panel Koneksi layanan. Ini token aplikasi lokal, berbeda dari API key OpenAI. Hapus clipboard setelah dipakai.

Antivirus membutuhkan waktu startup untuk memuat signature. API dan worker menunggu pemeriksaan health antivirus. Web/health API sendiri tidak membuktikan kredit LLM tersedia. Saldo API dan langganan aplikasi chat perlu diperiksa pada akun penyedia masing-masing.

## Hasil verifikasi lokal, 14 Desember 2026

- Seluruh layanan Compose berhasil dimulai: web, API, worker, PostgreSQL, Redis, ClamAV, runner.
- Materi sintetis melewati antivirus; string uji antivirus EICAR ditolak melalui API.
- Runner container menjalankan `print(sum([70, 80, 90]) / 3)` dan memberikan keluaran nyata `80.0`.
- Font yang dipilih terdeteksi tanpa substitusi. LibreOffice menghasilkan DOCX dan PDF delapan halaman dengan daftar isi yang diperbarui; seluruh halaman ditinjau visual.
- Ekspor yang diminta melalui API selesai lewat Redis/RQ worker. Unduhan dengan token berhasil dan akses tanpa token ditolak.
- Isi prosa pada uji tersebut menggunakan FixtureProvider berlabel simulasi; keberhasilan ini tidak membuktikan penulisan LLM live.

Perbaikan hasil pengujian: gunakan paket Debian `docker-cli` di runner (paket daemon `docker.io` tidak menjamin CLI terpasang dengan no-install-recommends); periksa `docker --version` saat build; tunggu antivirus healthy sebelum API/worker dimulai. Paket apt diunduh paralel dan diperiksa SHA-256 berdasarkan indeks paket terautentikasi, lalu tetap dipasang melalui apt.
