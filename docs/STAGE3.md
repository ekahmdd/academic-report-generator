# Antarmuka web tahap 3

React dengan Vite dipilih karena aplikasi ini berinteraksi dengan API FastAPI dan tidak memerlukan server rendering. Build menghasilkan aset statis; Nginx menyajikan UI dan meneruskan `/api/` ke backend pada origin yang sama. Tidak diperlukan konfigurasi CORS terbuka. Dokumentasi dasar: [Vite](https://vite.dev/guide/) dan [React Effects](https://react.dev/reference/react/useEffect).

## Menjalankan

Untuk UI pengembangan, gunakan Node.js 22.12+:

```sh
cd web
npm ci
npm run dev
```

Buka http://127.0.0.1:5173. Contoh sintetis dapat dilihat tanpa backend. Untuk proyek nyata, jalankan backend tahap 2 pada port 8000, buka panel Koneksi layanan, dan masukkan REPORT_API_TOKEN. Token hanya tersimpan dalam memori halaman; muat ulang membutuhkan pengisian ulang. ID proyek terakhir disimpan di localStorage agar pekerjaan dapat dilanjutkan. Tidak ada API key LLM di bundle frontend.

Untuk stack lengkap, ikuti `.env`, font, dan prasyarat Docker pada STAGE2.md, lalu `docker compose up --build -d`. Web tersedia di http://localhost:8080. Nginx membatasi ukuran request dan memberi header CSP. Konfigurasi hanya untuk penggunaan lokal; deployment publik membutuhkan autentikasi per pengguna dan hardening yang dijelaskan pada tahap 2.

## Alur pengguna

1. Isi identitas dan preferensi. Format dapat diubah pada form atau melalui preset JSON; backend memvalidasi preset lengkap.
2. Unggah materi atau tempel catatan. File dicek antivirus oleh backend. Materi yang berhasil diunggah tetap terlihat bila berkas berikutnya gagal.
3. Susun outline. Tinjau bukti, edit judul bagian, lalu simpan. Persetujuan dinonaktifkan selama perubahan belum disimpan. Revisi/hash terbaru dikirim ketika pengguna menyetujui.
4. Penulisan berjalan dalam antrean; UI memantau status tiap tiga detik. Jika koneksi terputus, pengguna dapat melanjutkan pemantauan atau membuka proyek dengan ID. Jangan menganggap halaman tertutup membatalkan job.
5. Tinjau isi dan pemeriksaan kemiripan. Pratinjau HTML adalah pratinjau isi, bukan jaminan pagination; PDF hasil ekspor memperlihatkan layout final. Unduh DOCX/PDF dan source.zip bila kode sumber dipilih. Seluruh unduhan memerlukan header autentikasi; token tidak dimasukkan ke URL.

Identitas dikunci setelah proyek dibuat; buat proyek baru untuk menggantinya. Urutan bagian mengikuti preset dan belum dapat diubah bebas di UI. Logo, penyuntingan isi per paragraf, pengelolaan referensi eksternal, akun pengguna, daftar semua proyek, dan ekstraksi format dari contoh kampus belum tersedia. UI menampilkan peringatan draf; tidak ada klaim bahwa pemeriksaan otomatis membuktikan seluruh isi benar.

## Pengujian

```sh
npm run build
npx playwright install chromium
npm test
```

Tes Playwright menguji alur form–materi–edit outline–persetujuan–penulisan–ekspor dengan API mock, unduhan berautentikasi, error layanan, teks berbahaya yang dirender sebagai teks, dan lebar mobile. Mock tidak membuktikan LLM live/Compose end-to-end. Tes backend terpisah menguji kontrak API serta Docker/Redis nyata di CI. Skenario live keseluruhan masih memerlukan layanan, font, dan API key yang dikonfigurasi.

Struktur: `web/src/main.jsx` untuk state dan komponen; `style.css` untuk layout responsif; `web/tests` untuk tes browser; `web/Dockerfile` dan `nginx.conf` untuk penyajian produksi lokal; `package-lock.json` mengunci dependensi.
