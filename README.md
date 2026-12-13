# SI-Quiz Digital — Sistem Manajemen & Koreksi Kuis Akademik (`ddp1-SAM-2`)

Aplikasi web berbasis Django untuk membantu **Asisten Dosen (Asdos)**, **Mahasiswa**, dan **Pengelola/Admin** dalam mengelola, mengoreksi, memublikasikan, serta meninjau banding hasil kuis secara digital.

## Deskripsi & Fitur Utama

- **Portal Login Terpisah & Dwibahasa (ID / EN)**: Akses masuk terisolasi antara Portal Mahasiswa (`/masuk/mahasiswa/`) dan Portal Asisten Dosen (`/masuk/asdos/`) dengan dukungan bahasa Indonesia dan Inggris.
- **Asisten Dosen (Asdos)**:
  - Mengelola kelas yang diampu, kode asdos, dan pengaturan tempat duduk (*seating arrangement* & nomor absen).
  - Membuat kuis, mencetak lembar soal/jawaban ber-QR, dan mengimpor hasil scan ADF.
  - Mengoreksi lembar jawaban PDF secara digital (anotasi, rubrik penilaian, dan publikasi nilai).
  - Meninjau pengajuan banding (*appeals*) dari mahasiswa serta melihat statistik nilai kelas.
  - Panduan interaktif (*tutorial*) di dalam workspace asdos.
- **Mahasiswa**:
  - Melihat lembar kuis yang sudah dikoreksi beserta catatan/anotasi asdos.
  - Memantau statistik nilai pribadi, arsip kuis, dan informasi tempat duduk ujian.
  - Menggunakan kalkulator simulasi nilai akhir.
  - Mengajukan banding nilai secara terstruktur.
- **Pengelola / Admin**:
  - Mengelola akun pengguna, memantau aktivitas sistem, serta membuat dan mengunduh cadangan data (*backup* ZIP).

---

## Prasyarat & Dependensi

### Prasyarat Sistem & Frontend
- **Python 3** (disarankan Python 3.10+ atau 3.13) beserta `pip`
- **SQLite** (bawaan Python/Django, digunakan sebagai database default `db.sqlite3`)
- **Koneksi internet** saat membuka UI di browser untuk memuat CDN **Bootstrap 5.3.3**, **Bootstrap Icons 1.11.3**, dan font **Plus Jakarta Sans**

### Dependensi Python (`requirements.txt`)
- `Django==6.1.3` — Framework web utama
- `asgiref==3.13.0` — Antarmuka ASGI untuk Django
- `sqlparse==0.6.1` — Parser SQL (dependensi internal Django)
- `tzdata==2026.6` — Data zona waktu (`Asia/Jakarta`)
- `PyMuPDF==2.2` — Pemrosesan PDF & gambar (render halaman, penggabungan PDF, penanaman QR, dan *flattening* anotasi)
- `numpy` — Digunakan oleh modul QR encoder/decoder internal (`quizzes/qr.py`); umumnya sudah terpasang atau dapat diinstal terpisah jika belum tersedia

---

## Instalasi

1. **Clone repository**
   ```bash
   git clone https://github.com/Nawaitsirk-2/ddp1-SAM-2.git
   cd ddp1-SAM-2
   ```

2. **Buat dan aktifkan virtual environment**
   - **Windows (PowerShell)**:
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```
   - **macOS / Linux**:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Instal dependensi Python**
   ```bash
   pip install -r requirements.txt
   ```

4. **Jalankan migrasi database**
   ```bash
   python manage.py migrate
   ```

5. **(Opsional) Isi data demo & buat akun admin**
   ```bash
   python manage.py seed_demo        # Membuat data kelas, kuis, dan akun demo (lihat demo_credentials.csv)
   python manage.py createsuperuser  # Membuat akun administrator (/admin/ & menu Pengelola)
   ```

---

## Cara Menjalankan

1. **Jalankan server pengembangan Django**
   ```bash
   python manage.py runserver
   ```
2. Buka browser dan akses:
   - Portal Masuk Utama: `http://127.0.0.1:8000/masuk/`
   - Panel Admin Django: `http://127.0.0.1:8000/admin/`

### Perintah Tambahan yang Berguna
```bash
python manage.py test             # Menjalankan seluruh automated test
python locale/compile_mo.py       # Mengompilasi ulang file terjemahan .po -> .mo
python manage.py backup_data      # Membuat arsip cadangan ZIP di folder backups/
```

### Variabel Environment Opsional
- `DJANGO_SECRET_KEY` — Secret key kustom untuk produksi
- `DJANGO_DEBUG` — Mode debug (`1` untuk aktif, `0` untuk nonaktif)
- `DJANGO_ALLOWED_HOSTS` — Daftar host yang diizinkan, dipisahkan koma
- `DJANGO_BACKUP_KEEP` — Jumlah arsip cadangan ZIP yang disimpan (default: `10`)

---

## Struktur Folder

```text
ddp1-SAM-2/
├── academics/                  # Model akademik, kelas, enrollment, & management commands
│   └── management/commands/    # Perintah seed_demo & backup_data
├── accounts/                   # Autentikasi, portal login terpisah, profil, & panel admin
│   └── templatetags/           # Custom template tags UI
├── appeals/                    # Fitur pengajuan & peninjauan banding nilai mahasiswa
├── config/                     # Konfigurasi utama Django (settings, urls, wsgi, asgi)
├── locale/                     # File translasi dwibahasa (ID/EN) & skrip compile_mo.py
├── quizzes/                    # Manajemen kuis, QR code, scan ADF, anotasi PDF, rubrik, statistik, & seating
├── static/                     # Aset statis frontend
│   ├── css/                    # Stylesheet utama (app.css)
│   └── js/                     # Skrip interaksi (app.js, annotation.js, tutorial.js)
├── templates/                  # Template HTML Django
│   ├── accounts/               # Halaman login portal, dashboard, profil, & admin
│   ├── appeals/                # Halaman daftar & form banding
│   ├── includes/               # Komponen sidebar, topbar, lang_switch, pagination, kalkulator
│   ├── quizzes/                # Halaman workspace kuis, koreksi, seating, rubrik, & statistik
│   └── base.html               # Layout dasar aplikasi
├── .gitignore                  # Daftar file/folder lokal yang diabaikan Git
├── manage.py                   # Entry point CLI Django
├── requirements.txt            # Daftar dependensi Python
└── README.md                   # Dokumentasi proyek
```

---

## Kontributor & Riwayat Pengerjaan Bertahap

Pengembangan proyek dilakukan secara bertahap oleh tim dengan riwayat commit yang terdokumentasi di Git (`git log`), mencakup:
- **Nawaitsirk-2 / Bagus (`yohanes.bagus@ui.ac.id`)** — Inisialisasi repository, fitur tutorial asisten dosen, serta kelengkapan dokumentasi `README.md`.
- **Emilio Gwayne Harrison Lukman (`emilio.gwayne@ui.ac.id`)** — Inisialisasi proyek & aplikasi Django, redesain UI biru-merah, portal login terpisah, fitur QR/ADF/rubrik/backup, dukungan dwibahasa, serta pembaruan branding **SI-Quiz Digital**.
- **ReginregerU1 (`maria.regina61@ui.ac.id`)** — Tampilan kode asdos, fitur *seating arrangement* & nomor absen, pembaruan UI *manage quizzes*, serta perapihan fitur generator QR soal.

## Dokumentasi penggunaan AI 

Semua penggunaan AI dalam pengembangan proyek dilampirkan berikut dalam bentuk chatlog dan dokumen PDF (Google Drive): 
- Claude       : https://claude.ai/share/5ed8e282-67d3-461d-a92a-a70d26754de8
- ChatGPT      : https://chatgpt.com/share/6b1e06f0-687c-83ec-8f1b-b9c5de7673b4
- Antigravity  : https://drive.google.com/drive/folders/1NRlkv9ceOVoiO2tZ-EvHP1l96c-Brd4h?
