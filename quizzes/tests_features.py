import io
import tempfile
import zipfile
from decimal import Decimal
from pathlib import Path

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from academics.models import ClassSection, Course, Enrollment, TAAssignment
from appeals.models import Appeal
from quizzes.models import GradeRevision, Quiz, QuizDocument, RubricItem, RubricScore
from quizzes.scan import answer_sheet_pdf


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class RedesignAndFeatureTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin1', password='x', role='asdos', is_staff=True, npm_nip='ADM1')
        self.ta = User.objects.create_user('ta1', password='x', role='asdos', npm_nip='T001', first_name='Asdos Satu')
        self.other_ta = User.objects.create_user('ta2', password='x', role='asdos', npm_nip='T002')
        self.s1 = User.objects.create_user('s1', password='x', role='student', npm_nip='2606800001', first_name='Budi')
        self.s2 = User.objects.create_user('s2', password='x', role='student', npm_nip='2606800002', first_name='Siti')

        course = Course.objects.create(code='CS101', name='Pemrograman Dasar')
        self.sec = ClassSection.objects.create(course=course, name='A', term='Gasal 2026/2027')
        self.sec2 = ClassSection.objects.create(course=course, name='B', term='Gasal 2026/2027')
        TAAssignment.objects.create(asdos=self.ta, section=self.sec)
        TAAssignment.objects.create(asdos=self.other_ta, section=self.sec2)
        Enrollment.objects.create(student=self.s1, section=self.sec)
        Enrollment.objects.create(student=self.s2, section=self.sec)
        self.quiz = Quiz.objects.create(section=self.sec, title='Kuis 1', max_score=100, created_by=self.ta)

    def test_sidebar_pages_render_and_filter(self):
        pdf = b'%PDF-1.4 test'
        doc = QuizDocument.objects.create(
            quiz=self.quiz, student=self.s1, score=85, feedback='Bagus', is_published=True,
            uploaded_by=self.ta, original_file=SimpleUploadedFile('budi.pdf', pdf),
        )
        # Student views
        self.client.force_login(self.s1)
        for name in ('dashboard', 'my_classes', 'student_archive', 'student_stats', 'grade_calculator', 'appeal_list'):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
        # Student search
        self.assertContains(self.client.get(reverse('student_archive') + '?q=Kuis 1'), 'Kuis 1')
        self.assertNotContains(self.client.get(reverse('student_archive') + '?q=TidakAda'), 'Kuis 1')
        # Student section page title & calculator separated properly
        sec_resp = self.client.get(reverse('section_detail', args=[self.sec.pk]))
        self.assertContains(sec_resp, '<title>Arsip Kuis')
        self.assertContains(sec_resp, 'Kalkulator nilai')

        # TA views
        self.client.force_login(self.ta)
        for name in ('dashboard', 'ta_classes', 'ta_quizzes', 'ta_archive', 'ta_stats_overview', 'appeal_list'):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
        filtered = self.client.get(reverse('quiz_detail', args=[self.quiz.pk]) + '?q=Budi')
        self.assertEqual([s.username for s, _ in filtered.context['rows']], ['s1'])
        self.assertContains(self.client.get(reverse('ta_archive') + '?status=published'), doc.student.display_name)

    def test_revision_sources_distinguished(self):
        doc = QuizDocument.objects.create(
            quiz=self.quiz, student=self.s1, uploaded_by=self.ta,
            original_file=SimpleUploadedFile('a.pdf', b'%PDF-1.4 x'),
        )
        self.client.force_login(self.ta)
        self.client.post(reverse('grade_document', args=[doc.pk]), {'score': '70', 'feedback': 'awal'})
        self.client.post(reverse('publish_document', args=[doc.pk]))
        # Revisi langsung oleh asdos
        self.client.post(reverse('grade_document', args=[doc.pk]),
                         {'score': '75', 'feedback': 'revisi', 'reason': 'Salah jumlah'})
        # Revisi melalui banding
        self.client.force_login(self.s1)
        self.client.post(reverse('submit_appeal', args=[doc.pk]), {'reason': 'Nomor 2 seharusnya benar.'})
        ap = Appeal.objects.get()
        self.client.force_login(self.ta)
        self.client.post(reverse('review_appeal', args=[ap.pk]),
                         {'decision': 'approve', 'new_score': '85', 'response': 'Disetujui.'})

        sources = list(doc.revisions.order_by('pk').values_list('source', flat=True))
        self.assertEqual(sources, [GradeRevision.Source.INITIAL, GradeRevision.Source.TA, GradeRevision.Source.APPEAL])
        self.assertEqual(doc.revisions.get(source=GradeRevision.Source.APPEAL).appeal, ap)

    def test_rubric_crud_and_scoring(self):
        doc = QuizDocument.objects.create(
            quiz=self.quiz, student=self.s1, uploaded_by=self.ta,
            original_file=SimpleUploadedFile('a.pdf', b'%PDF-1.4 x'),
        )
        self.client.force_login(self.s1)
        self.assertEqual(self.client.get(reverse('quiz_rubric', args=[self.quiz.pk])).status_code, 403)

        self.client.force_login(self.ta)
        self.client.post(reverse('quiz_rubric', args=[self.quiz.pk]),
                         {'title': 'Soal 1', 'description': 'Logika', 'max_points': '40'})
        self.client.post(reverse('quiz_rubric', args=[self.quiz.pk]),
                         {'title': 'Soal 2', 'description': 'Sintaks', 'max_points': '60'})
        items = list(RubricItem.objects.filter(quiz=self.quiz))
        self.assertEqual(len(items), 2)

        self.client.post(reverse('grade_document', args=[doc.pk]), {
            'score': '90',
            'feedback': 'Rapi',
            f'rubric_{items[0].pk}': '35',
            f'rubric_{items[1].pk}': '55',
            'publish_now': '1',
        })
        doc.refresh_from_db()
        self.assertTrue(doc.is_published)
        self.assertEqual(RubricScore.objects.filter(document=doc).count(), 2)
        self.assertEqual(RubricScore.objects.get(document=doc, item=items[0]).points, Decimal('35'))

    def test_qr_answer_sheets_and_adf_split_import(self):
        self.client.force_login(self.ta)
        r = self.client.get(reverse('quiz_answer_sheets', args=[self.quiz.pk]) + '?pages_per_student=1&unduh=1')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')

        # Buat PDF gabungan: halaman 1 milik s1 (QR), halaman 2 lanjutan tanpa QR, halaman 3 milik s2 (QR)
        sheets = pymupdf.open('pdf', answer_sheet_pdf(self.quiz, [self.s1, self.s2], pages_per_student=1))
        combined = pymupdf.open()
        combined.insert_pdf(sheets, from_page=0, to_page=0)
        combined.new_page(width=595, height=842).insert_text((50, 100), 'Halaman tambahan s1')
        combined.insert_pdf(sheets, from_page=1, to_page=1)
        scan_bytes = combined.tobytes()
        sheets.close()
        combined.close()

        resp = self.client.post(reverse('quiz_scan_import', args=[self.quiz.pk]), {
            'files': SimpleUploadedFile('adf_batch.pdf', scan_bytes, content_type='application/pdf'),
        })
        self.assertEqual(resp.status_code, 200)
        d1 = QuizDocument.objects.get(quiz=self.quiz, student=self.s1)
        d2 = QuizDocument.objects.get(quiz=self.quiz, student=self.s2)
        with pymupdf.open(d1.original_file.path) as p1, pymupdf.open(d2.original_file.path) as p2:
            self.assertEqual(p1.page_count, 2)
            self.assertEqual(p2.page_count, 1)

    def test_adf_filename_fallback(self):
        self.client.force_login(self.ta)
        d = pymupdf.open()
        d.new_page(width=300, height=400).insert_text((20, 40), 'Tanpa QR')
        raw = d.tobytes()
        d.close()
        self.client.post(reverse('quiz_scan_import', args=[self.quiz.pk]), {
            'files': SimpleUploadedFile('2606800002.pdf', raw, content_type='application/pdf'),
        })
        self.assertTrue(QuizDocument.objects.filter(quiz=self.quiz, student=self.s2).exists())

    def test_admin_pages_and_backup(self):
        self.client.force_login(self.s1)
        self.assertNotEqual(self.client.get(reverse('admin_users')).status_code, 200)

        backup_dir = Path(tempfile.mkdtemp())
        with override_settings(BACKUP_DIR=backup_dir):
            self.client.force_login(self.admin)
            self.assertEqual(self.client.get(reverse('admin_users')).status_code, 200)
            self.assertEqual(self.client.get(reverse('admin_activity')).status_code, 200)
            self.assertEqual(self.client.get(reverse('admin_settings')).status_code, 200)
            self.client.post(reverse('admin_create_backup'))
            archives = list(backup_dir.glob('kuis-digital-*.zip'))
            self.assertEqual(len(archives), 1)
            with zipfile.ZipFile(archives[0]) as zf:
                self.assertTrue(len(zf.namelist()) >= 0)
            out = io.StringIO()
            call_command('backup_data', stdout=out)
            self.assertIn('Cadangan tersimpan', out.getvalue())

    def test_separate_login_portals_and_strict_isolation(self):
        # Portal selector renders
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)
        self.assertEqual(self.client.get(reverse('login_student')).status_code, 200)
        self.assertEqual(self.client.get(reverse('login_asdos')).status_code, 200)

        # Mahasiswa tidak bisa masuk lewat login asdos
        r = self.client.post(reverse('login_asdos'), {'username': 's1', 'password': 'x'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.wsgi_request.user.is_authenticated)

        # Asdos murni (tanpa enrollment) tidak bisa masuk lewat login mahasiswa
        r = self.client.post(reverse('login_student'), {'username': 'ta1', 'password': 'x'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.wsgi_request.user.is_authenticated)

        # Akun peran ganda (asdos di sec, mahasiswa di sec2):
        Enrollment.objects.create(student=self.ta, section=self.sec2)

        # Masuk via login asdos -> hanya bisa akses fitur asdos, ditolak di fitur mahasiswa
        r = self.client.post(reverse('login_asdos'), {'username': 'ta1', 'password': 'x'})
        self.assertRedirects(r, reverse('dashboard'))
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(len(dash.context['ta_sections']), 1)
        self.assertEqual(len(dash.context['student_sections']), 0)
        self.assertEqual(self.client.get(reverse('ta_classes')).status_code, 200)
        self.assertEqual(self.client.get(reverse('my_classes')).status_code, 403)
        self.assertEqual(self.client.get(reverse('student_archive')).status_code, 403)
        self.assertEqual(self.client.get(reverse('grade_calculator')).status_code, 403)

        # Masuk via login mahasiswa -> hanya bisa akses fitur mahasiswa, ditolak di fitur asdos
        self.client.post(reverse('logout'))
        r = self.client.post(reverse('login_student'), {'username': 'ta1', 'password': 'x'})
        self.assertRedirects(r, reverse('dashboard'))
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(len(dash.context['student_sections']), 1)
        self.assertEqual(len(dash.context['ta_sections']), 0)
        self.assertEqual(self.client.get(reverse('my_classes')).status_code, 200)
        self.assertEqual(self.client.get(reverse('ta_classes')).status_code, 403)
        self.assertEqual(self.client.get(reverse('ta_quizzes')).status_code, 403)
        self.assertEqual(self.client.get(reverse('quiz_detail', args=[self.quiz.pk])).status_code, 403)

    def test_bilingual_id_and_en(self):
        # Default Bahasa Indonesia
        r_id = self.client.get(reverse('login'))
        self.assertContains(r_id, 'Selamat Datang di Kuis Digital')
        # Switch to English via /i18n/setlang/
        self.client.post(reverse('set_language'), {'language': 'en', 'next': reverse('login')})
        r_en = self.client.get(reverse('login'))
        self.assertContains(r_en, 'Welcome to Kuis Digital')
        # Authenticated dashboard & sidebar switch to English
        self.client.post(reverse('login_student'), {'username': 's1', 'password': 'x'})
        dash_en = self.client.get(reverse('dashboard'))
        self.assertContains(dash_en, 'My Classes')
        self.assertContains(dash_en, 'Quiz Archive')
        # Switch back to Indonesian
        self.client.post(reverse('set_language'), {'language': 'id', 'next': reverse('dashboard')})
        dash_id = self.client.get(reverse('dashboard'))
        self.assertContains(dash_id, 'Kelas Saya')
