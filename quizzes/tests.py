from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import ActivityLog, User
from academics.models import ClassSection, Course, Enrollment, TAAssignment
from appeals.models import Appeal
from quizzes.models import GradeRevision, Quiz, QuizDocument
import tempfile

PDF = b'%PDF-1.4 test'


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class FlowTests(TestCase):
    def setUp(self):
        mk = lambda n, npm: User.objects.create_user(n, password='x', npm_nip=npm)
        self.ta, self.other_ta = mk('ta', 'T1'), mk('ta2', 'T2')
        self.s1, self.s2 = mk('s1', '1'), mk('s2', '2')
        course = Course.objects.create(code='C', name='DDP')
        self.sec = ClassSection.objects.create(course=course, name='A', term='G')
        self.sec2 = ClassSection.objects.create(course=course, name='B', term='G')
        TAAssignment.objects.create(asdos=self.ta, section=self.sec)
        TAAssignment.objects.create(asdos=self.other_ta, section=self.sec2)
        for s in (self.s1, self.s2):
            Enrollment.objects.create(student=s, section=self.sec)
        self.quiz = Quiz.objects.create(section=self.sec, title='K1', max_score=100, created_by=self.ta)

    def upload(self, student, data=PDF, name='a.pdf'):
        self.client.force_login(self.ta)
        return self.client.post(reverse('quiz_detail', args=[self.quiz.pk]),
                                {'student': student.pk, 'file': SimpleUploadedFile(name, data)})

    def graded_doc(self, publish=True):
        self.upload(self.s1)
        doc = QuizDocument.objects.get()
        self.client.post(reverse('grade_document', args=[doc.pk]), {'score': '80', 'feedback': 'ok'})
        if publish:
            self.client.post(reverse('publish_document', args=[doc.pk]))
        doc.refresh_from_db()
        return doc

    def test_upload_grade_publish_and_logs(self):
        doc = self.graded_doc()
        self.assertEqual(doc.score, Decimal('80')); self.assertTrue(doc.is_published)
        self.assertEqual(GradeRevision.objects.count(), 1)
        actions = set(ActivityLog.objects.values_list('action', flat=True))
        self.assertTrue({'Unggah dokumen', 'Ubah nilai', 'Publikasi nilai'} <= actions)

    def test_invalid_upload_rejected(self):
        self.upload(self.s1, b'bukan pdf', 'a.pdf')
        self.upload(self.s1, PDF, 'a.exe')
        self.assertEqual(QuizDocument.objects.count(), 0)

    def test_student_sees_only_own_published_file(self):
        doc = self.graded_doc(publish=False)
        self.client.force_login(self.s1)
        self.assertEqual(self.client.get(reverse('document_file', args=[doc.pk])).status_code, 403)  # belum publish
        doc.publish()
        self.assertEqual(self.client.get(reverse('document_file', args=[doc.pk])).status_code, 200)
        self.client.force_login(self.s2)
        self.assertEqual(self.client.get(reverse('document_file', args=[doc.pk])).status_code, 403)  # bukan miliknya

    def test_other_ta_and_students_cannot_manage(self):
        self.client.force_login(self.other_ta)
        self.assertEqual(self.client.get(reverse('quiz_detail', args=[self.quiz.pk])).status_code, 403)
        self.client.force_login(self.s1)
        self.assertEqual(self.client.get(reverse('quiz_detail', args=[self.quiz.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('quiz_create', args=[self.sec.pk])).status_code, 403)

    def test_score_above_max_rejected_and_change_needs_reason(self):
        doc = self.graded_doc(publish=False)
        url = reverse('grade_document', args=[doc.pk])
        self.client.post(url, {'score': '150'}); doc.refresh_from_db()
        self.assertEqual(doc.score, Decimal('80'))
        self.client.post(url, {'score': '90'}); doc.refresh_from_db()   # tanpa alasan
        self.assertEqual(doc.score, Decimal('80'))
        self.client.post(url, {'score': '90', 'reason': 'salah hitung'}); doc.refresh_from_db()
        self.assertEqual(doc.score, Decimal('90')); self.assertEqual(doc.revisions.count(), 2)

    def test_appeal_flow(self):
        doc = self.graded_doc()
        self.client.force_login(self.s2)   # bukan pemilik
        self.assertEqual(self.client.post(reverse('submit_appeal', args=[doc.pk]), {'reason': 'x' * 20}).status_code, 403)
        self.client.force_login(self.s1)
        self.client.post(reverse('submit_appeal', args=[doc.pk]), {'reason': 'Soal 2 seharusnya benar.'})
        ap = Appeal.objects.get(); self.assertEqual(ap.status, 'pending')
        self.client.force_login(self.s2)
        self.assertEqual(self.client.post(reverse('review_appeal', args=[ap.pk]), {}).status_code, 403)
        self.client.force_login(self.ta)
        self.client.post(reverse('review_appeal', args=[ap.pk]),
                         {'decision': 'approve', 'new_score': '95', 'response': 'Benar, dinaikkan.'})
        ap.refresh_from_db(); doc.refresh_from_db()
        self.assertEqual(ap.status, 'approved'); self.assertEqual(doc.score, Decimal('95'))
        self.assertEqual(doc.revisions.count(), 2)

    def test_dual_role_dashboard(self):
        Enrollment.objects.create(student=self.ta, section=self.sec2)
        self.client.force_login(self.ta)
        r = self.client.get(reverse('dashboard'))
        self.assertEqual(len(r.context['ta_sections']), 1); self.assertEqual(len(r.context['student_sections']), 1)
