# Digital Quiz Management System — Kuis Digital (`ddp1-SAM-2`)

Aplikasi Django berbahasa Indonesia untuk membantu asisten dosen (asdos) dan mahasiswa mengelola, mengoreksi, memublikasikan, serta meninjau banding hasil kuis secara digital.

## Menjalankan
```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo        # data demo (kata sandi semua akun: demo12345)
python manage.py createsuperuser  # untuk akun administrator (/admin/ & menu Pengelola)
python manage.py runserver
python manage.py test             # menjalankan tes otomatis
python manage.py backup_data      # membuat arsip cadangan ZIP di folder backups/
```
Variabel environment opsional: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (`1`/`0`), `DJANGO_ALLOWED_HOSTS` (dipisah koma), `DJANGO_BACKUP_KEEP` (jumlah arsip cadangan yang disimpan, default `10`).

## Status Fitur
| Fitur | Status |
|---|---|
| Login lokal, beranda per peran (mahasiswa, asdos, peran ganda), akses per kelas | Selesai |
| Kelas, mata kuliah, enrollment, penugasan asdos | Selesai |
| Buat kuis, unggah foto/PDF satuan, beri nilai, publikasi | Selesai |
| Ruang koreksi digital: pena, stabilo, centang/silang, teks, penghapus, geser, urungkan/ulangi, zoom, lompat halaman | Selesai |
| Unduh PDF hasil koreksi (dokumen asli tidak pernah ditimpa) | Selesai |
| Banding dan revisi nilai (membedakan *Revisi melalui banding* & *Koreksi oleh asdos*) | Selesai |
| Statistik kelas, grafik distribusi nilai, ekspor CSV, statistik pribadi, kalkulator nilai | Selesai |
| QR Code lembar jawaban per mahasiswa, pengenalan QR, unggah banyak PDF & pemisahan otomatis (impor scan ADF) | Selesai |
| Rubrik penilaian per kuis (penjumlahan otomatis ke nilai) | Selesai |
| Pencarian & filter pada kuis, arsip dokumen, banding, pengguna, dan riwayat aktivitas | Selesai |
| Manajemen pengguna, riwayat aktivitas, pengaturan & cadangan data otomatis (`backup_data` + UI admin) | Selesai |
| Deteksi kemiripan tugas berbasis teks, anotasi mode offline | Rencana |
| SSO UI / SCELE / SLCM / SIASISTEN | Belum, menunggu akses integrasi |
