# Verifikasi Tahap 1

Status: renderer DOCX/PDF selesai dan dapat dijalankan melalui CLI. Pipeline LLM, sandbox eksekusi kode, dan antarmuka web belum diimplementasikan.

## Tes otomatis

Rangkaian tes terakhir dijalankan pada 6 Desember 2026 dengan hasil **38 lulus, 0 gagal, 0 error, 0 dilewati** dalam 137,153 detik. Bukti mesin tersedia dalam `test-results.xml`. Pada 13 Desember 2026, hasil tes dan checksum artefak diperiksa kembali; tes tidak diulang karena kode tidak berubah.

Tes mencakup kontrak JSON, konfigurasi preset, integritas gambar dan referensi, hash kode, penolakan output bebas, sitasi APA/IEEE, pemisahan dokumen, pembaruan field DOCX, ekspor PDF nyata, dan tabel 100 baris dengan header berulang.

Lingkungan konversi yang diuji: Windows, LibreOffice 26.8.3.1 dengan Python UNO bawaan, Times New Roman dan Courier New. Versi dependensi Python tercatat dalam `requirements-tested.txt`. Linux dan macOS belum diuji.

## Pemeriksaan visual

Pada 13 Desember 2026, PDF final dirasterisasi menggunakan Poppler dan setiap halaman diperiksa:

| Dokumen | Jumlah halaman | Hasil |
| --- | ---: | --- |
| Contoh lengkap | 9 | Sampul, daftar isi, margin, tabel, gambar, kode, placeholder, dan footer terbaca |
| Pendahuluan terpisah | 4 | Sampul sendiri, halaman romawi, dan isi dimulai dari 1 |
| Praktikum terpisah | 8 | Nomor bab dan halaman dimulai ulang; daftar pustaka sesuai sitasi dalam file |

Tidak ditemukan teks terpotong, objek bertumpuk, halaman kosong tak disengaja, atau rujukan halaman yang rusak pada contoh final. Checksum seluruh artefak cocok dengan manifest masing-masing. Pemeriksaan ini berlaku untuk contoh yang disertakan; masukan baru tetap perlu ditinjau setelah render.

## Batasan yang harus dipahami

- Angka `80.0` adalah fixture untuk pengujian renderer, bukan hasil eksekusi sandbox. Label tersebut terlihat dalam dokumen.
- Identitas penyusun dan institusi adalah contoh. Logo belum diberikan dan ditampilkan sebagai placeholder.
- Sumber contoh diberi `[perlu diverifikasi]`; renderer belum memeriksa keberadaan atau dukungan faktual sumber secara otomatis.
- Setelah isi atau urutan bagian diubah manual di Word, jalankan renderer kembali untuk membangun ulang indeks dan penomoran caption.
- Konverter memakai profil sementara dan pipe UNO lokal; antivirus, karantina unggahan, autentikasi, dan isolasi layanan publik menjadi pekerjaan tahap berikutnya.
