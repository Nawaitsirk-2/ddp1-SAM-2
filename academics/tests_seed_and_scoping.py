import csv
import io
import tempfile
from decimal import Decimal
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.access import ta_students
from academics.management.commands.seed_demo import COURSES, STUDENTS, TA_GROUPS, TAS
from academics.models import ClassSection, Course, Enrollment, TAAssignment
from accounts.models import User
from appeals.models import Appeal
from quizzes.models import GradeRevision, Quiz, QuizDocument


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class SeedDemoAndScopingTests(TestCase):
    def setUp(self):
        self.csv_file = Path(tempfile.mkdtemp()) / 'demo_credentials.csv'
        call_command('seed_demo', csv_path=str(self.csv_file), stdout=io.StringIO())

    def test_exact_counts_and_idempotency(self):
        # Jalankan ulang seed_demo untuk memastikan idempotent
        call_command('seed_demo', csv_path=str(self.csv_file), stdout=io.StringIO())

        self.assertEqual(User.objects.filter(role='student', is_active=True).count(), 20)
        self.assertEqual(User.objects.filter(role='asdos', is_active=True).count(), 6)
        self.assertEqual(Course.objects.filter(code__in=[c for c, _ in COURSES]).count(), 3)
        self.assertEqual(ClassSection.objects.filter(course__code__in=[c for c, _ in COURSES]).count(), 3)
        self.assertEqual(TAAssignment.objects.count(), 6)
        self.assertEqual(Enrollment.objects.count(), 60)
        self.assertEqual(Enrollment.objects.filter(ta_assignment__isnull=False).count(), 60)

        for code, _ in COURSES:
            sec = ClassSection.objects.get(course__code=code)
            self.assertEqual(sec.ta_assignments.count(), 2)
            for ta_assign in sec.ta_assignments.all():
                self.assertEqual(ta_assign.student_enrollments.count(), 10)
                self.assertEqual(ta_students(ta_assign.asdos, sec).count(), 10)

        # Verifikasi isi demo_credentials.csv (header + 26 baris)
        with self.csv_file.open('r', encoding='utf-8') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], ['ID', 'Full name', 'Username', 'Initial password', 'Role', 'NPM/NIP', 'Assigned course'])
        self.assertEqual(len(rows) - 1, 26)

    def test_password_preservation_and_explicit_reset(self):
        u = User.objects.get(username='mhs001')
        u.set_password('CustomNewPass123!')
        u.save()

        # Tanpa --reset-passwords: kata sandi baru tetap dipertahankan
        call_command('seed_demo', csv_path=str(self.csv_file), stdout=io.StringIO())
        u.refresh_from_db()
        self.assertTrue(u.check_password('CustomNewPass123!'))

        # Dengan --reset-passwords: kembali ke kata sandi awal
        call_command('seed_demo', '--reset-passwords', csv_path=str(self.csv_file), stdout=io.StringIO())
        u.refresh_from_db()
        self.assertTrue(u.check_password(STUDENTS[0][3]))

    def test_all_26_logins_and_portal_isolation(self):
        for _, _, username, pw, _ in STUDENTS:
            r = self.client.post(reverse('login_student'), {'username': username, 'password': pw})
            self.assertRedirects(r, reverse('dashboard'), msg_prefix=username)
            self.client.post(reverse('logout'))

        for _, _, _, username, pw, _ in TAS:
            r = self.client.post(reverse('login_asdos'), {'username': username, 'password': pw})
            self.assertRedirects(r, reverse('dashboard'), msg_prefix=username)
            self.client.post(reverse('logout'))

        # Penolakan lintas portal
        r = self.client.post(reverse('login_asdos'), {'username': 'mhs001', 'password': STUDENTS[0][3]})
        self.assertFalse(r.wsgi_request.user.is_authenticated)
        r = self.client.post(reverse('login_student'), {'username': 'asdos_ddp01', 'password': TAS[0][4]})
        self.assertFalse(r.wsgi_request.user.is_authenticated)

    def test_ta_10_student_scoping_and_backend_access_control(self):
        ddp_sec = ClassSection.objects.get(course__code='DDP')
        md_sec = ClassSection.objects.get(course__code='MD')
        ddp_quiz = Quiz.objects.filter(section=ddp_sec).first()
        md_quiz = Quiz.objects.filter(section=md_sec).first()

        ta1 = User.objects.get(username='asdos_ddp01')
        ta2 = User.objects.get(username='asdos_ddp02')
        s1 = User.objects.get(username='mhs001')   # bimbingan asdos_ddp01
        s11 = User.objects.get(username='mhs011')  # bimbingan asdos_ddp02

        doc_s1 = QuizDocument.objects.create(
            quiz=ddp_quiz, student=s1, uploaded_by=ta1,
            original_file=SimpleUploadedFile('s1.pdf', b'%PDF-1.4 a'),
        )
        doc_s11 = QuizDocument.objects.create(
            quiz=ddp_quiz, student=s11, uploaded_by=ta2,
            original_file=SimpleUploadedFile('s11.pdf', b'%PDF-1.4 b'),
        )

        # Login sebagai asdos_ddp01
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': TAS[0][4]})

        # Hanya melihat 10 mahasiswa bimbingannya di detail kuis
        qd = self.client.get(reverse('quiz_detail', args=[ddp_quiz.pk]))
        self.assertEqual(len(qd.context['rows']), 10)
        self.assertNotIn(s11.pk, [u.pk for u, _ in qd.context['rows']])

        # Tidak bisa unggah dokumen untuk mhs011 (bukan bimbingannya)
        self.client.post(reverse('quiz_detail', args=[ddp_quiz.pk]), {
            'student': s11.pk,
            'file': SimpleUploadedFile('x.pdf', b'%PDF-1.4 x'),
        })
        doc_s11.refresh_from_db()
        self.assertEqual(doc_s11.uploaded_by_id, ta2.pk)

        # Ditolak (403) mengakses dokumen mhs011 maupun mata kuliah lain (MD)
        self.assertEqual(self.client.get(reverse('grade_document', args=[doc_s11.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('workspace_edit', args=[doc_s11.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('document_file', args=[doc_s11.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('publish_document', args=[doc_s11.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('quiz_detail', args=[md_quiz.pk])).status_code, 403)

        # Boleh menilai & memublikasikan dokumen mhs001
        self.client.post(reverse('grade_document', args=[doc_s1.pk]), {'score': '88', 'feedback': 'Bagus', 'publish_now': '1'})
        doc_s1.refresh_from_db()
        self.assertEqual(doc_s1.score, Decimal('88'))
        self.assertTrue(doc_s1.is_published)

        # mhs001 mengajukan banding -> asdos_ddp02 tidak bisa meninjau banding mhs001
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_student'), {'username': 'mhs001', 'password': STUDENTS[0][3]})
        self.client.post(reverse('submit_appeal', args=[doc_s1.pk]), {'reason': 'Mohon cek ulang nomor 2.'})
        ap = Appeal.objects.get(document=doc_s1)

        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp02', 'password': TAS[1][4]})
        self.assertEqual(self.client.get(reverse('review_appeal', args=[ap.pk])).status_code, 403)

        # asdos_ddp01 boleh menyetujui banding mhs001
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': TAS[0][4]})
        self.client.post(reverse('review_appeal', args=[ap.pk]), {
            'decision': 'approve', 'new_score': '92', 'response': 'Dinaikkan.',
        })
        doc_s1.refresh_from_db()
        self.assertEqual(doc_s1.score, Decimal('92'))
        self.assertEqual(doc_s1.revisions.count(), 2)

    def test_model_clean_constraints(self):
        ddp_sec = ClassSection.objects.get(course__code='DDP')
        md_sec = ClassSection.objects.get(course__code='MD')
        ta1 = User.objects.get(username='asdos_ddp01')
        s1 = User.objects.get(username='mhs001')
        md_ta_assign = TAAssignment.objects.filter(section=md_sec).first()

        # Mahasiswa tidak boleh ditugaskan sebagai asdos
        with self.assertRaises(ValidationError):
            TAAssignment(asdos=s1, section=ddp_sec).clean()
        # Asdos tidak boleh didaftarkan sebagai mahasiswa
        with self.assertRaises(ValidationError):
            Enrollment(student=ta1, section=ddp_sec).clean()
        # TAAssignment harus dari kelas yang sama
        with self.assertRaises(ValidationError):
            Enrollment(student=s1, section=ddp_sec, ta_assignment=md_ta_assign).clean()
