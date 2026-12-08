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

## Dependensi Python (requirements.txt)
'Django'==6.1.3 — Framework web utama\
'asgiref'==3.13.0 — Antarmuka ASGI untuk Django\
'sqlparse'==0.6.1 — Parser SQL (dependensi Django)\
'tzdata'==2026.6 — Data zona waktu (Asia/Jakarta)\
'PyMuPDF'==2.2 — Pemrosesan PDF/gambar (render halaman, penggabungan, penanaman QR, dan flattening anotasi)\
'numpy' — Digunakan oleh modul QR encoder/decoder internal (quizzes/qr.py); umumnya terpasang bersama PyMuPDF atau dapat diinstal terpisah jika belum tersedia\

## Prasyarat Sistem & Frontend
'Python 3' (disarankan Python 3.10+ / 3.13) dan pip\
'SQLite' (bawaan Python/Django, digunakan sebagai database default db.sqlite3)\
Koneksi internet saat menjalankan UI di browser untuk memuat 'CDN Bootstrap 5.3.3', 'Bootstrap Icons 1.11.3', dan font Plus Jakarta Sans\
