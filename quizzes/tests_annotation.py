import json
import tempfile

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import ActivityLog, User
from academics.models import ClassSection, Course, Enrollment, TAAssignment
from quizzes import pdf as pdfmod
from quizzes.models import Annotation, Quiz, QuizDocument


def make_pdf(pages=2):
    d = pymupdf.open()
    for i in range(pages):
        d.new_page(width=400, height=500).insert_text((50, 100), f'Jawaban halaman {i + 1}')
    return d.tobytes()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class AnnotationTests(TestCase):
    def setUp(self):
        mk = lambda n, npm: User.objects.create_user(n, password='x', npm_nip=npm)
        self.ta, self.ta2, self.s1, self.s2 = mk('ta', 'T1'), mk('ta2', 'T2'), mk('s1', '=1+1'), mk('s2', '2')
        sec = ClassSection.objects.create(course=Course.objects.create(code='C', name='DDP'), name='A', term='G')
        sec2 = ClassSection.objects.create(course=sec.course, name='B', term='G')
        TAAssignment.objects.create(asdos=self.ta, section=sec); TAAssignment.objects.create(asdos=self.ta2, section=sec2)
        for s in (self.s1, self.s2):
            Enrollment.objects.create(student=s, section=sec)
        self.quiz = Quiz.objects.create(section=sec, title='K1', max_score=100, created_by=self.ta)
        self.raw = make_pdf()
        self.doc = QuizDocument.objects.create(quiz=self.quiz, student=self.s1, score=80, uploaded_by=self.ta,
                                               original_file=SimpleUploadedFile('a.pdf', self.raw))
        self.url = reverse('annotations', args=[self.doc.pk])
        self.good = {'pages': {'0': [
            {'t': 'pen', 'c': '#e11d48', 'w': 0.004, 'p': [[.1, .1], [.2, .2]]},
            {'t': 'hl', 'c': '#facc15', 'w': 0.02, 'p': [[.1, .3], [.4, .3]]},
            {'t': 'check', 'c': '#16a34a', 'x': .5, 'y': .5}, {'t': 'cross', 'c': '#e11d48', 'x': .6, 'y': .6},
            {'t': 'text', 'c': '#2563eb', 'x': .1, 'y': .8, 's': 'Rumus salah'}]}}

    def save(self, payload):
        return self.client.post(self.url, json.dumps(payload), content_type='application/json')

    def test_save_load_and_original_untouched(self):
        self.client.force_login(self.ta)
        self.assertEqual(self.save(self.good).status_code, 200)
        self.assertEqual(Annotation.objects.get().page, 0)
        self.assertEqual(len(self.client.get(self.url).json()['pages']['0']), 5)
        self.doc.original_file.open('rb'); self.assertEqual(self.doc.original_file.read(), self.raw)  # asli utuh
        self.assertIn('Simpan anotasi', set(ActivityLog.objects.values_list('action', flat=True)))

    def test_invalid_payloads_rejected(self):
        self.client.force_login(self.ta)
        bad = [{'pages': {'0': [{'t': 'script', 'c': '#000000'}]}},
               {'pages': {'0': [{'t': 'check', 'c': 'red', 'x': .1, 'y': .1}]}},
               {'pages': {'0': [{'t': 'check', 'c': '#000000', 'x': 5, 'y': .1}]}},
               {'pages': {'9': []}}, {'pages': {'0': 'x'}}, {'nope': 1}]
        for b in bad:
            self.assertEqual(self.save(b).status_code, 400, b)
        self.assertEqual(Annotation.objects.count(), 0)
        self.assertEqual(self.client.post(self.url, 'bukan json', content_type='application/json').status_code, 400)

    def test_permissions(self):
        for who in (self.ta2, self.s2):   # asdos kelas lain & mahasiswa lain
            self.client.force_login(who)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.save(self.good).status_code, 403)
            self.assertEqual(self.client.get(reverse('page_image', args=[self.doc.pk, 0])).status_code, 403)
            self.assertEqual(self.client.get(reverse('workspace_edit', args=[self.doc.pk])).status_code, 403)
        # pemilik: tidak boleh menyimpan & tidak boleh melihat sebelum publish
        self.client.force_login(self.s1)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.doc.publish()
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.save(self.good).status_code, 403)
        self.assertEqual(self.client.get(reverse('workspace_edit', args=[self.doc.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse('workspace_view', args=[self.doc.pk])).status_code, 200)

    def test_page_render_and_bounds(self):
        self.client.force_login(self.ta)
        r = self.client.get(reverse('page_image', args=[self.doc.pk, 1]))
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'image/png')); self.assertTrue(r.content.startswith(b'\x89PNG'))
        self.assertEqual(self.client.get(reverse('page_image', args=[self.doc.pk, 5])).status_code, 404)

    def test_flatten_creates_new_pdf_with_marks(self):
        self.client.force_login(self.ta)
        self.save(self.good)
        r = self.client.get(reverse('download_corrected', args=[self.doc.pk]))
        out = b''.join(r.streaming_content)
        self.assertTrue(out.startswith(b'%PDF'))
        new = pymupdf.open('pdf', out)
        self.assertEqual(new.page_count, 2)
        self.assertIn('Rumus salah', new[0].get_text())
        self.assertGreater(len(new[0].get_drawings()), 0)
        self.assertNotIn('Rumus salah', pymupdf.open('pdf', self.raw)[0].get_text())

    def test_image_document_supported(self):
        px = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 60), False); px.clear_with(255)
        doc = QuizDocument.objects.create(quiz=self.quiz, student=self.s2, uploaded_by=self.ta,
                                          original_file=SimpleUploadedFile('f.png', px.tobytes('png')))
        self.assertEqual(pdfmod.page_count(doc), 1)
        self.client.force_login(self.ta)
        self.assertEqual(self.client.get(reverse('page_image', args=[doc.pk, 0])).status_code, 200)

    def test_stats_export_and_permissions(self):
        QuizDocument.objects.create(quiz=self.quiz, student=self.s2, score=60, uploaded_by=self.ta,
                                    original_file=SimpleUploadedFile('b.pdf', self.raw))
        self.client.force_login(self.ta)
        s = self.client.get(reverse('quiz_stats', args=[self.quiz.pk])).context['s']
        self.assertEqual((float(s['avg']), float(s['max']), float(s['min']), s['n']), (70.0, 80.0, 60.0, 2))
        csv_text = self.client.get(reverse('export_csv', args=[self.quiz.pk])).content.decode('utf-8-sig')
        self.assertIn("'=1+1", csv_text); self.assertNotIn(',=1+1', csv_text)   # anti formula injection
        for who in (self.ta2, self.s1):
            self.client.force_login(who)
            self.assertEqual(self.client.get(reverse('quiz_stats', args=[self.quiz.pk])).status_code, 403)
            self.assertEqual(self.client.get(reverse('export_csv', args=[self.quiz.pk])).status_code, 403)

    def test_student_page_has_personal_stats(self):
        self.doc.publish(); self.client.force_login(self.s1)
        r = self.client.get(reverse('section_detail', args=[self.quiz.section_id]))
        self.assertAlmostEqual(r.context['stats']['avg'], 80.0)
        self.assertContains(r, 'Kalkulator nilai'); self.assertContains(r, 'value="80.00"')
