import io
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import pymupdf
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import ClassSection, Course, Enrollment, TAAssignment
from accounts.models import User
from quizzes import seating
from quizzes.models import ExamRoom, Quiz, SeatingAssignment


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class SeatingArrangementAndRollNumberTests(TestCase):
    def setUp(self):
        self.ta1 = User.objects.create_user(
            'asdos_ddp01', password='x', role='asdos',
            first_name='Bimbimboy', last_name='Bololo', npm_nip='TA-DDP-01', ta_code='BIO',
        )
        self.ta2 = User.objects.create_user(
            'asdos_ddp02', password='x', role='asdos',
            first_name='Shafira', last_name='Putri', npm_nip='TA-DDP-02', ta_code='SZP',
        )
        self.other_ta = User.objects.create_user(
            'asdos_md01', password='x', role='asdos',
            first_name='Vania', last_name='Putri', npm_nip='TA-MD-01', ta_code='VPR',
        )

        self.ddp = Course.objects.create(code='DDP', name='Dasar-Dasar Pemrograman')
        self.md = Course.objects.create(code='MD', name='Matematika Diskrit')
        self.sec_ddp = ClassSection.objects.create(course=self.ddp, name='A', term='Gasal 2026/2027')
        self.sec_md = ClassSection.objects.create(course=self.md, name='A', term='Gasal 2026/2027')

        self.ta1_assign = TAAssignment.objects.create(asdos=self.ta1, section=self.sec_ddp)
        self.ta2_assign = TAAssignment.objects.create(asdos=self.ta2, section=self.sec_ddp)
        TAAssignment.objects.create(asdos=self.other_ta, section=self.sec_md)

        # 6 mahasiswa bimbingan ta1 + 2 mahasiswa bimbingan ta2
        self.ta1_students = []
        for i in range(1, 7):
            st = User.objects.create_user(
                f'mhs{i:03d}', password='x', role='student',
                first_name=f'Student{i}', last_name='Alpha',
                npm_nip=f'26068000{i:02d}', roll_number=f'R{i:03d}',
            )
            Enrollment.objects.create(student=st, section=self.sec_ddp, ta_assignment=self.ta1_assign)
            self.ta1_students.append(st)

        self.ta2_students = []
        for i in (11, 12):
            st = User.objects.create_user(
                f'mhs{i:03d}', password='x', role='student',
                first_name=f'Student{i}', last_name='Beta',
                npm_nip=f'26068000{i:02d}', roll_number=f'R{i:03d}',
            )
            Enrollment.objects.create(student=st, section=self.sec_ddp, ta_assignment=self.ta2_assign)
            self.ta2_students.append(st)

        self.quiz = Quiz.objects.create(section=self.sec_ddp, title='UTS DDP', max_score=100, created_by=self.ta1)
        self.seating_url = reverse('quiz_seating', args=[self.quiz.pk])
        self.pdf_url = reverse('quiz_seating_pdf', args=[self.quiz.pk])
        self.xlsx_url = reverse('quiz_seating_xlsx', args=[self.quiz.pk])
        self.student_seating_url = reverse('student_quiz_seating', args=[self.quiz.pk])
        self.profile_url = reverse('user_profile')

    def test_serpentine_grid_matches_reference_floorplan(self):
        # Contoh referensi: RUANG KELAS A2.08 (6 baris x 5 kolom = 30 kursi)
        grid = seating.serpentine_grid(6, 5)
        self.assertEqual(grid, [
            [26, 27, 28, 29, 30],
            [25, 24, 23, 22, 21],
            [16, 17, 18, 19, 20],
            [15, 14, 13, 12, 11],
            [6, 7, 8, 9, 10],
            [5, 4, 3, 2, 1],
        ])

    def test_seating_generator_access_control_and_three_dummy_rooms(self):
        # Mahasiswa ditolak pada generator asdos
        self.client.post(reverse('login_student'), {'username': 'mhs001', 'password': 'x'})
        self.assertEqual(self.client.get(self.seating_url).status_code, 403)
        self.assertEqual(self.client.get(self.pdf_url).status_code, 403)
        self.assertEqual(self.client.get(self.xlsx_url).status_code, 403)

        # Asdos kelas lain ditolak
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_md01', 'password': 'x'})
        self.assertEqual(self.client.get(self.seating_url).status_code, 403)

        # Asdos kelas ini boleh mengakses & otomatis mendapat 3 ruang ujian dummy
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        resp = self.client.get(self.seating_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(ExamRoom.objects.count(), 3)
        self.assertContains(resp, 'RUANG KELAS A2.08')
        self.assertContains(resp, 'RUANG KELAS A2.09')
        self.assertContains(resp, 'RUANG KELAS A3.01')

    def test_generate_across_three_rooms_chairs_only_roll_number_and_pdf(self):
        rooms = seating.ensure_default_exam_rooms()
        room_ids = [str(r.pk) for r in rooms]

        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        resp = self.client.post(self.seating_url, {
            'rooms': room_ids,
            'order_mode': 'roll_asc',
            'distribution': 'balanced',
            'spacing': 'alternate',
        }, follow=True)
        self.assertEqual(resp.status_code, 200)

        # Semua 6 mahasiswa ta1 terdistribusi merata (2 per ruang) di 3 ruang ujian
        assignments = list(SeatingAssignment.objects.filter(quiz=self.quiz, student__in=self.ta1_students))
        self.assertEqual(len(assignments), 6)
        by_room = {}
        for a in assignments:
            by_room.setdefault(a.room.code, []).append(a)
        self.assertEqual(set(by_room.keys()), {'A2.08', 'A2.09', 'A3.01'})
        for code in ('A2.08', 'A2.09', 'A3.01'):
            self.assertEqual(len(by_room[code]), 2)

        # Verifikasi halaman denah menonjolkan kartu unduhan Excel (.xlsx) & tidak menampilkan grid duplikat di halaman
        self.assertContains(resp, '_DenahDuduk.xlsx')
        self.assertContains(resp, self.xlsx_url)
        self.assertNotContains(resp, 'class="seat-chair')

        # Unduh PDF denah cetak -> 3 halaman (1 per ruang), HANYA roll number di kursi (tidak ada nama/NPM)
        pdf_resp = self.client.get(self.pdf_url)
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        with pymupdf.open('pdf', pdf_resp.content) as doc:
            self.assertEqual(doc.page_count, 3)
            full_text = '\n'.join(doc[i].get_text() for i in range(doc.page_count))
        for rn in ('R001', 'R002', 'R003', 'R004', 'R005', 'R006'):
            self.assertIn(rn, full_text)
        self.assertIn('AREA MEJA', full_text)
        self.assertIn('RUANG KELAS A2.08', full_text)
        self.assertNotIn('Student1', full_text)
        self.assertNotIn('2606800001', full_text)

        # TA2 juga bisa menempatkan mahasiswanya di ruang yang sama tanpa bentrok atau menghapus penempatan TA1
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp02', 'password': 'x'})
        resp2 = self.client.post(self.seating_url, {
            'rooms': [room_ids[0]],
            'order_mode': 'random',
            'distribution': 'sequential',
            'spacing': 'adjacent',
        }, follow=True)
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(SeatingAssignment.objects.filter(quiz=self.quiz).count(), 8)

    def test_profile_roll_number_visibility_for_student_and_ta(self):
        rooms = seating.ensure_default_exam_rooms()
        seating.generate_seating(self.quiz, rooms=[rooms[0]], students=self.ta1_students, assigned_by=self.ta1, order_mode='roll_asc')

        # Mahasiswa melihat roll number miliknya sendiri di Profil, tidak melihat roll number mahasiswa lain
        self.client.post(reverse('login_student'), {'username': 'mhs001', 'password': 'x'})
        prof = self.client.get(self.profile_url)
        self.assertEqual(prof.status_code, 200)
        self.assertContains(prof, 'R001')
        self.assertContains(prof, 'RUANG KELAS A2.08')
        self.assertNotContains(prof, 'Student2 Alpha')
        self.assertNotContains(prof, 'R002')

        # Mahasiswa bisa melihat denah ruang ujiannya dengan kursi miliknya ditandai & tanpa nama mahasiswa lain
        s_plan = self.client.get(self.student_seating_url)
        self.assertEqual(s_plan.status_code, 200)
        self.assertContains(s_plan, 'seat-chair occupied mine')
        self.assertContains(s_plan, 'R001')
        self.assertNotContains(s_plan, 'Student2')

        # TA melihat semua roll number mahasiswa bimbingannya di Profil, tapi tidak mahasiswa TA lain
        self.client.post(reverse('logout'))
        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        ta_prof = self.client.get(self.profile_url)
        self.assertEqual(ta_prof.status_code, 200)
        for i in range(1, 7):
            self.assertContains(ta_prof, f'R{i:03d}')
            self.assertContains(ta_prof, f'Student{i} Alpha')
        self.assertNotIn('R011', ta_prof.content.decode('utf-8'))
        self.assertNotIn('Student11', ta_prof.content.decode('utf-8'))

    def test_excel_seating_plan_workbook_structure_and_privacy(self):
        rooms = seating.ensure_default_exam_rooms()
        seating.generate_seating(
            self.quiz, rooms=rooms, students=self.ta1_students,
            assigned_by=self.ta1, order_mode='roll_asc', distribution='balanced',
        )

        self.client.post(reverse('login_asdos'), {'username': 'asdos_ddp01', 'password': 'x'})
        resp = self.client.get(self.xlsx_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertIn('.xlsx', resp['Content-Disposition'])

        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            names = set(zf.namelist())
            for req in ('[Content_Types].xml', '_rels/.rels', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels', 'xl/styles.xml'):
                self.assertIn(req, names)

            # Semua berkas XML dapat diparsing valid tanpa galat
            for entry in names:
                ET.fromstring(zf.read(entry))

            wb = ET.fromstring(zf.read('xl/workbook.xml'))
            ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            sheet_names = [el.attrib['name'] for el in wb.findall('.//m:sheet', ns)]
            self.assertEqual(sheet_names, ['A2.08', 'A2.09', 'A3.01', 'Daftar Asdos'])

            # Lembar denah ruang (sheet1..3): hanya roll number (tidak ada nama/NPM mahasiswa)
            floorplan_texts = []
            for idx in (1, 2, 3):
                ws_xml = zf.read(f'xl/worksheets/sheet{idx}.xml').decode('utf-8')
                floorplan_texts.append(ws_xml)
                self.assertIn('AREA MEJA', ws_xml)
                self.assertIn('PINTU', ws_xml)
                self.assertNotIn('Student1', ws_xml)
                self.assertNotIn('2606800001', ws_xml)
            joined_plans = '\n'.join(floorplan_texts)
            for i in range(1, 7):
                self.assertIn(f'R{i:03d}', joined_plans)
            self.assertIn('RUANG KELAS A2.08', joined_plans)
            self.assertIn('KAPASITAS 30', joined_plans)

            # Lembar Daftar Asdos (sheet4): memuat 6 mahasiswa bimbingan ta1, tanpa mahasiswa ta2
            roster_xml = zf.read('xl/worksheets/sheet4.xml').decode('utf-8')
            for i in range(1, 7):
                self.assertIn(f'R{i:03d}', roster_xml)
                self.assertIn(f'Student{i} Alpha', roster_xml)
            self.assertNotIn('R011', roster_xml)
            self.assertNotIn('Student11', roster_xml)
