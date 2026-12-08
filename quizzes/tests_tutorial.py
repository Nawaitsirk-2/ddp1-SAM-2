import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import ClassSection, Course, Enrollment, TAAssignment
from accounts.models import User
from appeals.models import Appeal
from quizzes.models import GradeRevision, Quiz, QuizDocument


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class TATutorialAndUIFixesTests(TestCase):
    def setUp(self):
        self.ta = User.objects.create_user('ta_tut', password='x', role='asdos', npm_nip='T100', ta_code='TUT')
        self.student = User.objects.create_user('mhs_tut', password='x', role='student', npm_nip='2606800999')
        self.course = Course.objects.create(code='IF101', name='Algoritma')
        self.sec = ClassSection.objects.create(course=self.course, name='A', term='Gasal 2026/2027')

    def test_profile_has_tutorial_button_for_ta_only(self):
        self.client.force_login(self.ta)
        r = self.client.get(reverse('user_profile'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'id="btnStartTaTutorial"')
        self.assertContains(r, 'Ubah Kode Asdos')
        self.assertContains(r, 'Tutorial Asisten Dosen')

        self.client.force_login(self.student)
        rs = self.client.get(reverse('user_profile'))
        self.assertEqual(rs.status_code, 200)
        self.assertNotContains(rs, 'id="btnStartTaTutorial"')

    def test_tutorial_demo_routes_for_ta_without_data(self):
        self.client.force_login(self.ta)
        for name in (
            'tutorial_demo_section',
            'tutorial_demo_quiz_create',
            'tutorial_demo_quiz_prepare',
            'tutorial_demo_quiz_qr',
            'tutorial_demo_quiz_detail',
            'tutorial_demo_appeal_review',
        ):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200, name)

        # Fallback dummy pada ta_classes dan appeal_list saat ?tutorial=1
        self.assertContains(self.client.get(reverse('ta_classes') + '?tutorial=1'), 'data-tour="manage-class-btn"')
        self.assertContains(self.client.get(reverse('appeal_list') + '?tutorial=1'), 'data-tour="appeal-review-btn"')

        # Mahasiswa tidak boleh mengakses halaman tutorial asdos
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('tutorial_demo_section')).status_code, 403)

    def test_appeal_review_initial_history_has_no_dash(self):
        TAAssignment.objects.create(asdos=self.ta, section=self.sec)
        Enrollment.objects.create(student=self.student, section=self.sec)
        quiz = Quiz.objects.create(section=self.sec, title='Kuis 1', max_score=100, created_by=self.ta)
        doc = QuizDocument.objects.create(
            quiz=quiz, student=self.student, score=Decimal('80.00'), is_published=True,
            uploaded_by=self.ta, original_file=SimpleUploadedFile('a.pdf', b'%PDF-1.4 x'),
        )
        GradeRevision.objects.create(
            document=doc, old_score=None, new_score=Decimal('80.00'),
            reason='Input nilai awal', source=GradeRevision.Source.INITIAL, revised_by=self.ta,
        )
        appeal = Appeal.objects.create(document=doc, student=self.student, reason='Mohon ditinjau kembali nilainya.')

        self.client.force_login(self.ta)
        resp = self.client.get(reverse('review_appeal', args=[appeal.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, '<div class="t-score">–')
        self.assertContains(resp, '<div class="t-score">80</div>')
