import io
import os
import tempfile
import zipfile

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import ClassSection, Course, Enrollment, TAAssignment
from accounts.models import ActivityLog, User
from quizzes import naming, scan
from quizzes.models import Quiz, QuizDocument


def make_question_paper_pdf(pages=2):
    """Buat file PDF kertas soal berisi teks padat dan kotak jawaban."""
    doc = pymupdf.open()
    for p in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((45, 50), f'SOAL KUIS DDP - HALAMAN {p + 1}', fontsize=14, fontname='hebo')
        y = 120
        for q in range(1, 7):
            page.insert_text((45, y), f'{p * 6 + q}. Jelaskan kompleksitas algoritma dan tuliskan kode Python.', fontsize=10)
            page.draw_rect(pymupdf.Rect(45, y + 10, 540, y + 85), color=(0.2, 0.2, 0.2), width=0.8)
            y += 105
    data = doc.tobytes()
    doc.close()
    return data


def make_question_paper_png():
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 800, 1100), False)
    pix.clear_with(255)
    return pix.tobytes('png')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class QuestionPaperQRAndSortingTests(TestCase):
    def setUp(self):
        self.staff_only = User.objects.create_user(
            'admin_nonta', password='x', role='asdos', is_staff=True, npm_nip='ADM-01',
        )
        self.ta1 = User.objects.create_user(
            'asdos_ddp01', password='x', role='asdos',
            first_name='Bimbimboy', last_name='Bololo', npm_nip='TA-DDP-01', ta_code='BIO',
        )
        self.ta2 = User.objects.create_user(
            'asdos_ddp02', password='x', role='asdos',
            first_name='Shafira', last_name='Zahra Putri', npm_nip='TA-DDP-02', ta_code='SZP',
        )
        self.other_ta = User.objects.create_user(
            'asdos_md01', password='x', role='asdos',
            first_name='Vania', last_name='Putri', npm_nip='TA-MD-01', ta_code='VPR',
        )
        self.s1 = User.objects.create_user(
            'mhs001', password='x', role='student',
            first_name='Adrian', last_name='Pratama Wijaya', npm_nip='2606800001',
        )
        self.s2 = User.objects.create_user(
            'mhs002', password='x', role='student',
            first_name='Nadia', last_name='Putri Maharani', npm_nip='2606800002',
        )
        self.s3 = User.objects.create_user(
            'mhs011', password='x', role='student',
            first_name='Yoga', last_name='Prasetyo', npm_nip='2606800011',
        )

        self.ddp = Course.objects.create(code='DDP', name='Dasar-Dasar Pemrograman')
        self.md = Course.objects.create(code='MD', name='Matematika Diskrit')
        self.sec_ddp = ClassSection.objects.create(course=self.ddp, name='A', term='Gasal 2026/2027')
        self.sec_md = ClassSection.objects.create(course=self.md, name='A', term='Gasal 2026/2027')

        self.ta1_assign = TAAssignment.objects.create(asdos=self.ta1, section=self.sec_ddp)
        self.ta2_assign = TAAssignment.objects.create(asdos=self.ta2, section=self.sec_ddp)
        TAAssignment.objects.create(asdos=self.other_ta, section=self.sec_md)

        Enrollment.objects.create(student=self.s1, section=self.sec_ddp, ta_assignment=self.ta1_assign)
        Enrollment.objects.create(student=self.s2, section=self.sec_ddp, ta_assignment=self.ta1_assign)
        Enrollment.objects.create(student=self.s3, section=self.sec_ddp, ta_assignment=self.ta2_assign)

        self.quiz = Quiz.objects.create(section=self.sec_ddp, title='Kuis 1', max_score=100, created_by=self.ta1)
        self.qr_url = reverse('quiz_question_paper_qr', args=[self.quiz.pk])
        self.import_url = reverse('quiz_scan_import', args=[self.quiz.pk])
        self.zip_url = reverse('quiz_export_sorted_zip', args=[self.quiz.pk])

    def test_asisten_dosen_only_access_control(self):
        # Mahasiswa ditolak
        self.client.post(reverse('login_student'), {'username': 'mhs001', 'password': 'x'})
        self.assertEqual(self.client.get(self.qr_url).status_code, 403)
        self.assertEqual(self.client.get(self.import_url).status_code, 403)
        self.assertEqual(self.client.get(self.zip_url).status_code, 403)

        # Asdos kelas lain ditolak
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_md01', 'password': 'x'})
        self.assertEqual(self.client.get(self.qr_url).status_code, 403)
        self.assertEqual(self.client.get(self.zip_url).status_code, 403)

        # Admin tanpa TAAssignment di kelas ini ditolak
        self.client.post(reverse('logout'))
        self.client.force_login(self.staff_only)
        self.assertEqual(self.client.get(self.qr_url).status_code, 403)

        # Akun peran ganda masuk via portal mahasiswa ditolak
        Enrollment.objects.create(student=self.ta1, section=self.sec_md)
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_student'), {'username': 'asdos_ddp01', 'password': 'x'})
        self.assertEqual(self.client.get(self.qr_url).status_code, 403)

        # Masuk via portal asdos -> diizinkan & hanya melihat 2 mahasiswa bimbingannya
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        resp = self.client.get(self.qr_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['student_count'], 2)
        self.assertContains(resp, 'AdrianPratamaWijaya_2606800001_BIO.pdf')
        self.assertNotContains(resp, 'YogaPrasetyo')

    def test_generate_qr_within_question_paper_and_roundtrip_rename_and_sort(self):
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        paper_bytes = make_question_paper_pdf(pages=2)

        for position in ('top_right', 'bottom_left', 'header_band'):
            resp = self.client.post(self.qr_url, {
                'question_paper': SimpleUploadedFile('soal_kuis1.pdf', paper_bytes, content_type='application/pdf'),
                'qr_position': position,
                'stamp_pages': 'all',
                'output_format': 'combined_pdf',
            })
            self.assertEqual(resp.status_code, 200, position)
            self.assertEqual(resp['Content-Type'], 'application/pdf')
            self.assertIn('DDP_A_Kuis1_QRsheets.pdf', resp['Content-Disposition'])

            with pymupdf.open('pdf', resp.content) as generated:
                # 2 mahasiswa bimbingan ta1 x 2 halaman soal = 4 halaman
                self.assertEqual(generated.page_count, 4, position)
                # Teks soal asli tetap ada
                self.assertIn('SOAL KUIS DDP - HALAMAN 1', generated[0].get_text())
                self.assertIn('SOAL KUIS DDP - HALAMAN 2', generated[1].get_text())
                # Kode QR pada tiap halaman terbaca & mengidentifikasi mahasiswa yang benar
                self.assertEqual(scan.parse_payload(scan.read_page_qr(generated[0])), (self.quiz.pk, self.s1.pk))
                self.assertEqual(scan.parse_payload(scan.read_page_qr(generated[1])), (self.quiz.pk, self.s1.pk))
                self.assertEqual(scan.parse_payload(scan.read_page_qr(generated[2])), (self.quiz.pk, self.s2.pk))
                self.assertEqual(scan.parse_payload(scan.read_page_qr(generated[3])), (self.quiz.pk, self.s2.pk))

        # Simulasikan unggah kembali kertas soal ber-QR (stamp halaman pertama saja -> halaman ke-2 ikut ke mahasiswa sama)
        first_only = self.client.post(self.qr_url, {
            'question_paper': SimpleUploadedFile('soal_kuis1.pdf', paper_bytes, content_type='application/pdf'),
            'qr_position': 'header_band',
            'stamp_pages': 'first',
            'output_format': 'combined_pdf',
        })
        self.assertEqual(first_only.status_code, 200)

        imp = self.client.post(self.import_url, {
            'files': SimpleUploadedFile('hasil_scan_adf.pdf', first_only.content, content_type='application/pdf'),
        })
        self.assertEqual(imp.status_code, 200)

        d1 = QuizDocument.objects.get(quiz=self.quiz, student=self.s1)
        d2 = QuizDocument.objects.get(quiz=self.quiz, student=self.s2)

        # Verifikasi format nama file: StudentName_NPM_CodeOfTeachingAssistant.pdf (pakai ta_code personal BIO)
        self.assertEqual(d1.formatted_filename, 'AdrianPratamaWijaya_2606800001_BIO.pdf')
        self.assertEqual(d2.formatted_filename, 'NadiaPutriMaharani_2606800002_BIO.pdf')

        # Verifikasi tersortir ke folder tugas (SubjectName_ClassName_NameofQuiz) per mahasiswa di disk
        assign_dir = naming.assignment_folder_name(self.quiz)
        self.assertEqual(assign_dir, 'DDP_A_Kuis1')
        self.assertEqual(
            d1.original_file.name.replace('\\', '/'),
            'quiz_docs/DDP_A_Kuis1/AdrianPratamaWijaya_2606800001/AdrianPratamaWijaya_2606800001_BIO.pdf',
        )
        self.assertEqual(
            d2.original_file.name.replace('\\', '/'),
            'quiz_docs/DDP_A_Kuis1/NadiaPutriMaharani_2606800002/NadiaPutriMaharani_2606800002_BIO.pdf',
        )
        self.assertTrue(os.path.isfile(d1.original_file.path))
        self.assertTrue(os.path.isfile(d2.original_file.path))

        with pymupdf.open(d1.original_file.path) as p1, pymupdf.open(d2.original_file.path) as p2:
            self.assertEqual(p1.page_count, 2)
            self.assertEqual(p2.page_count, 2)

        # Verifikasi tampilan hasil impor menampilkan nama file & folder
        self.assertContains(imp, 'AdrianPratamaWijaya_2606800001_BIO.pdf')
        self.assertContains(imp, 'NadiaPutriMaharani_2606800002_BIO.pdf')

        # Verifikasi unduhan dokumen memakai nama file baru
        dl = self.client.get(reverse('document_file', args=[d1.pk]) + '?download=1')
        self.assertEqual(dl.status_code, 200)
        self.assertIn('AdrianPratamaWijaya_2606800001_BIO.pdf', dl['Content-Disposition'])
        dl.close()

        # Verifikasi ekspor ZIP folder tersortir berisi struktur folder tugas/mahasiswa/nama_file
        zresp = self.client.get(self.zip_url)
        self.assertEqual(zresp.status_code, 200)
        self.assertEqual(zresp['Content-Type'], 'application/zip')
        self.assertIn('DDP_A_Kuis1.zip', zresp['Content-Disposition'])
        with zipfile.ZipFile(io.BytesIO(zresp.content)) as zf:
            names = set(zf.namelist())
        self.assertEqual(names, {
            'DDP_A_Kuis1/AdrianPratamaWijaya_2606800001/AdrianPratamaWijaya_2606800001_BIO.pdf',
            'DDP_A_Kuis1/NadiaPutriMaharani_2606800002/NadiaPutriMaharani_2606800002_BIO.pdf',
        })
        self.assertTrue(ActivityLog.objects.filter(user=self.ta1, action='Generate QR kertas soal').exists())

    def test_zip_output_image_question_paper_and_ta_scoping_on_upload(self):
        # TA2 membuat kertas soal ber-QR dari gambar PNG untuk mahasiswa bimbingannya (s3)
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp02', 'password': 'x'})
        png_bytes = make_question_paper_png()

        zresp = self.client.post(self.qr_url, {
            'question_paper': SimpleUploadedFile('soal_gambar.png', png_bytes, content_type='image/png'),
            'qr_position': 'top_left',
            'stamp_pages': 'all',
            'output_format': 'zip',
        })
        self.assertEqual(zresp.status_code, 200)
        self.assertEqual(zresp['Content-Type'], 'application/zip')
        self.assertIn('DDP_A_Kuis1_QRsheets.zip', zresp['Content-Disposition'])

        assign_dir = naming.assignment_folder_name(self.quiz)
        qr_dir = naming.qr_sheets_name(self.quiz)
        self.assertEqual(qr_dir, 'DDP_A_Kuis1_QRsheets')
        expected_entry = f'{qr_dir}/YogaPrasetyo_2606800011/YogaPrasetyo_2606800011_SZP.pdf'
        with zipfile.ZipFile(io.BytesIO(zresp.content)) as zf:
            self.assertEqual(zf.namelist(), [expected_entry])
            s3_pdf_bytes = zf.read(expected_entry)

        # Jika TA1 mencoba mengunggah kertas milik mahasiswa bimbingan TA2 -> ditolak sebagai unassigned
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        wrong_ta_resp = self.client.post(self.import_url, {
            'files': SimpleUploadedFile('scan_s3.pdf', s3_pdf_bytes, content_type='application/pdf'),
        })
        self.assertEqual(wrong_ta_resp.status_code, 200)
        self.assertFalse(QuizDocument.objects.filter(quiz=self.quiz, student=self.s3).exists())
        self.assertContains(wrong_ta_resp, 'kelompok bimbingan Anda')

        # Jika TA2 mengunggah kertas tersebut -> berhasil, diganti nama dengan SZP, dan disortir
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp02', 'password': 'x'})
        ok_resp = self.client.post(self.import_url, {
            'files': SimpleUploadedFile('scan_s3.pdf', s3_pdf_bytes, content_type='application/pdf'),
        })
        self.assertEqual(ok_resp.status_code, 200)
        d3 = QuizDocument.objects.get(quiz=self.quiz, student=self.s3)
        self.assertEqual(d3.formatted_filename, 'YogaPrasetyo_2606800011_SZP.pdf')
        self.assertIn(f'quiz_docs/{assign_dir}/YogaPrasetyo_2606800011/', d3.original_file.name.replace('\\', '/'))

        # Timpa dokumen yang sudah ada tetap menjaga nama file bersih tanpa akhiran acak
        rep_resp = self.client.post(self.import_url, {
            'files': SimpleUploadedFile('scan_s3_v2.pdf', s3_pdf_bytes, content_type='application/pdf'),
            'replace_existing': 'on',
        })
        self.assertEqual(rep_resp.status_code, 200)
        d3.refresh_from_db()
        self.assertEqual(d3.formatted_filename, 'YogaPrasetyo_2606800011_SZP.pdf')

    def test_ta_self_service_code_name_input_and_uniqueness(self):
        code_url = reverse('ta_code_settings')

        # Mahasiswa tidak boleh mengakses pengaturan kode asdos
        self.client.post(reverse('login_student'), {'username': 'mhs001', 'password': 'x'})
        self.assertEqual(self.client.get(code_url).status_code, 403)

        # Asdos mengosongkan lalu mengisi ulang kode personal (huruf kecil -> otomatis kapital)
        self.ta1.ta_code = None
        self.ta1.save()
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})

        # Peringatan muncul saat kode belum diisi
        qr_page = self.client.get(self.qr_url)
        self.assertContains(qr_page, 'Kode Asisten Dosen belum diisi.')

        # Tidak boleh memakai kode milik asdos lain (SZP)
        dup = self.client.post(code_url, {'ta_code': 'szp'})
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, 'sudah digunakan')

        # Simpan kode personal 'bio' -> otomatis dinormalisasi menjadi 'BIO' & redirect kembali ke halaman QR
        ok = self.client.post(code_url, {'ta_code': 'bio', 'next': self.qr_url})
        self.assertRedirects(ok, self.qr_url)
        self.ta1.refresh_from_db()
        self.assertEqual(self.ta1.ta_code, 'BIO')
        self.assertContains(self.client.get(self.qr_url), 'AdrianPratamaWijaya_2606800001_BIO.pdf')

    def test_renamed_labels_combined_qr_page_and_batch_below_single(self):
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        self.client.post(reverse('set_language'), {'language': 'en', 'next': reverse('quiz_detail', args=[self.quiz.pk])})

        detail = self.client.get(reverse('quiz_detail', args=[self.quiz.pk]))
        self.assertEqual(detail.status_code, 200)
        html = detail.content.decode('utf-8')
        # Halaman Koreksi & Penilaian: tab 2-halaman, statistik ringkas, impor batch di bawah satuan
        self.assertIn('Prepare Quiz', html)
        self.assertIn('Grading & Sheets', html)
        self.assertIn('class="compact-stats"', html)
        self.assertNotIn('class="card stat-card"', html)
        self.assertIn('Import Single Quiz Sheet Scan', html)
        self.assertIn('Import Batch Scans Folder', html)
        self.assertNotIn('Import ADF Scans', html)
        self.assertNotIn('Upload Quiz Sheet Photo / PDF (Single)', html)
        self.assertLess(html.index('Import Single Quiz Sheet Scan'), html.index('Import Batch Scans Folder'))

        # Halaman Persiapan Kuis: tanpa tab switch, kartu besar Quiz Paper with QR Generator + Rubric di samping, Roll Number List di dalam Seating Generator Settings
        prep = self.client.get(reverse('quiz_prepare', args=[self.quiz.pk]))
        self.assertEqual(prep.status_code, 200)
        prep_html = prep.content.decode('utf-8')
        self.assertNotIn('class="quiz-phase-tabs"', prep_html)
        self.assertIn('Quiz Paper with QR Generator', prep_html)
        self.assertIn('Manage Rubric', prep_html)
        self.assertIn('Seating Generator Settings', prep_html)
        self.assertIn('Roll Number List', prep_html)
        self.assertLess(prep_html.index('Quiz Paper with QR Generator'), prep_html.index('Seating Generator Settings'))
        self.assertLess(prep_html.index('Seating Generator Settings'), prep_html.index('Roll Number List'))

        # Halaman gabungan Quiz Paper with QR Generator memuat Opsi 1 (soal) dan Opsi 2 (lembar kosong)
        qr_page = self.client.get(self.qr_url)
        self.assertEqual(qr_page.status_code, 200)
        self.assertContains(qr_page, 'Quiz Paper with QR Generator')
        self.assertContains(qr_page, 'Option 1: Embed QR into Question Paper')
        self.assertContains(qr_page, 'Option 2: Generate Blank QR Answer Sheets')

        # Akses /lembar-qr/ tanpa ?unduh=1 mengarahkan ke halaman gabungan
        redir = self.client.get(reverse('quiz_answer_sheets', args=[self.quiz.pk]))
        self.assertRedirects(redir, self.qr_url)
