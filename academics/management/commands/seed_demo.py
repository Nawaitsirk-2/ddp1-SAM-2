import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from academics.models import ClassSection, Course, Enrollment, TAAssignment
from accounts.models import User
from quizzes.models import Quiz
from quizzes.seating import ensure_default_exam_rooms

STUDENTS = [
    ('S01', 'Adrian Pratama Wijaya', 'mhs001', 'CXW9j8RGtjBX#K', '2606800001'),
    ('S02', 'Nadia Putri Maharani', 'mhs002', 'DFPaJhcZtCf*34', '2606800002'),
    ('S03', 'Rizky Ramadhan Hakim', 'mhs003', 'zzoZ43AAsJ#KvQ', '2606800003'),
    ('S04', 'Citra Ayu Lestari', 'mhs004', 'AiJbu6R%8YVnWd', '2606800004'),
    ('S05', 'Bima Arya Saputra', 'mhs005', '$5b6yDytA8mkpi', '2606800005'),
    ('S06', 'Salsabila Nur Aini', 'mhs006', '$*DT%Y7yjWpyHE', '2606800006'),
    ('S07', 'Fajar Maulana Putra', 'mhs007', 'E$cdptCL4#ZvTa', '2606800007'),
    ('S08', 'Keisha Anindya Putri', 'mhs008', 'fXZpG@og*&ag2u', '2606800008'),
    ('S09', 'Dimas Alfarizi', 'mhs009', 'B9TS&YL7ecFtig', '2606800009'),
    ('S10', 'Farah Nabila Syah', 'mhs010', 'boS*WxFek72Uy%', '2606800010'),
    ('S11', 'Yoga Prasetyo', 'mhs011', 'evbPdSiN6HB$rE', '2606800011'),
    ('S12', 'Clarissa Angela Putri', 'mhs012', 'zANaSh7Q8b#jCU', '2606800012'),
    ('S13', 'Rafi Akbar Maulana', 'mhs013', '%UaxXv#t5@M4vS', '2606800013'),
    ('S14', 'Intan Permata Sari', 'mhs014', 'czmPWRV*neok7D', '2606800014'),
    ('S15', 'Bagas Firmansyah', 'mhs015', '@jXXTS%4zuiVR#', '2606800015'),
    ('S16', 'Tiara Safitri', 'mhs016', '!F7ax9acE!4Rsn', '2606800016'),
    ('S17', 'Reza Mahendra', 'mhs017', '2pDRnLV5%$YyXQ', '2606800017'),
    ('S18', 'Alya Khairunnisa', 'mhs018', '5GxU#qKQ&66xVB', '2606800018'),
    ('S19', 'Kevin Jonathan', 'mhs019', 'QgDZy$XEpx!6Hc', '2606800019'),
    ('S20', 'Putri Amelia', 'mhs020', '&WX82bx%932&kU', '2606800020'),
]

TAS = [
    ('A01', 'Ananda Putra Prakoso', 'DDP', 'asdos_ddp01', 's*F%!xC9zpwyyv', 'TA-DDP-01'),
    ('A02', 'Shafira Zahra Putri', 'DDP', 'asdos_ddp02', 'i*&&q9EfgGFDLm', 'TA-DDP-02'),
    ('A04', 'Vania Putri Ramadhani', 'MD', 'asdos_md01', 'K35xAE729L!9xQ', 'TA-MD-01'),
    ('A05', 'Aditya Rizky Kurniawan', 'MD', 'asdos_md02', 'q6dp%3A#JaQeCH', 'TA-MD-02'),
    ('A07', 'Bintang Mahesa Pratama', 'KAL', 'asdos_kal01', '532n%zSGfHXqqq', 'TA-KAL-01'),
    ('A08', 'Rania Dwipayanti', 'KAL', 'asdos_kal02', 'iN6BVRPMa&3%xd', 'TA-KAL-02'),
]

# Kode personal Asisten Dosen yang ditetapkan universitas (mis. BIO, APP).
TA_CODES = {
    'asdos_ddp01': 'APP',
    'asdos_ddp02': 'SZP',
    'asdos_md01': 'VPR',
    'asdos_md02': 'ARK',
    'asdos_kal01': 'BMP',
    'asdos_kal02': 'RDW',
}

COURSES = [
    ('DDP', 'Dasar-Dasar Pemrograman'),
    ('MD', 'Matematika Diskrit'),
    ('KAL', 'Kalkulus'),
]

TERM = 'Gasal 2026/2027'

# Peta (course_code, ta_username) -> daftar ID mahasiswa bimbingan
TA_GROUPS = {
    ('DDP', 'asdos_ddp01'): ['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10'],
    ('DDP', 'asdos_ddp02'): ['S11', 'S12', 'S13', 'S14', 'S15', 'S16', 'S17', 'S18', 'S19', 'S20'],
    ('MD', 'asdos_md01'): ['S01', 'S03', 'S05', 'S07', 'S09', 'S11', 'S13', 'S15', 'S17', 'S19'],
    ('MD', 'asdos_md02'): ['S02', 'S04', 'S06', 'S08', 'S10', 'S12', 'S14', 'S16', 'S18', 'S20'],
    ('KAL', 'asdos_kal01'): ['S01', 'S04', 'S05', 'S08', 'S09', 'S12', 'S13', 'S16', 'S17', 'S20'],
    ('KAL', 'asdos_kal02'): ['S02', 'S03', 'S06', 'S07', 'S10', 'S11', 'S14', 'S15', 'S18', 'S19'],
}

LEGACY_USERNAMES = ('asdos1', 'asdos2', 'mhs1', 'mhs2', 'mhs3')


def _split_name(full_name):
    parts = full_name.strip().split(' ', 1)
    return parts[0], parts[1] if len(parts) > 1 else ''


class Command(BaseCommand):
    help = 'Menyiapkan 26 akun demo (20 mahasiswa, 6 asdos), 3 mata kuliah, dan pemetaan bimbingan.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset-passwords',
            action='store_true',
            help='Setel ulang kata sandi 26 akun demo ke kata sandi awal.',
        )
        parser.add_argument(
            '--csv-path',
            default=str(Path(settings.BASE_DIR) / 'demo_credentials.csv'),
            help='Lokasi output file demo_credentials.csv.',
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        reset_pw = opts['reset_passwords']

        # Nonaktifkan akun demo lama (jika ada) & bebaskan NPM agar tidak bentrok dengan mhs001..mhs003.
        legacy = User.objects.filter(username__in=LEGACY_USERNAMES, is_superuser=False)
        for u in legacy:
            Enrollment.objects.filter(student=u).delete()
            TAAssignment.objects.filter(asdos=u).delete()
            u.npm_nip = None
            u.is_active = False
            u.save(update_fields=['npm_nip', 'is_active'])

        students_by_id = {}
        for idx, (sid, full_name, username, pw, npm) in enumerate(STUDENTS, start=1):
            first, last = _split_name(full_name)
            default_roll = f'R{idx:03d}'
            u, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': first,
                    'last_name': last,
                    'npm_nip': npm,
                    'roll_number': default_roll,
                    'role': User.Role.STUDENT,
                    'is_active': True,
                },
            )
            if created:
                u.set_password(pw)
                u.save()
            else:
                u.first_name = first
                u.last_name = last
                u.npm_nip = npm
                if not u.roll_number:
                    u.roll_number = default_roll
                u.role = User.Role.STUDENT
                u.is_active = True
                if reset_pw:
                    u.set_password(pw)
                u.save()
            students_by_id[sid] = u

        tas_by_username = {}
        for tid, full_name, course_code, username, pw, nip in TAS:
            first, last = _split_name(full_name)
            default_ta_code = TA_CODES.get(username)
            u, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': first,
                    'last_name': last,
                    'npm_nip': nip,
                    'ta_code': default_ta_code,
                    'role': User.Role.ASDOS,
                    'is_active': True,
                },
            )
            if created:
                u.set_password(pw)
                u.save()
            else:
                u.first_name = first
                u.last_name = last
                u.npm_nip = nip
                if not u.ta_code and default_ta_code:
                    u.ta_code = default_ta_code
                u.role = User.Role.ASDOS
                u.is_active = True
                if reset_pw:
                    u.set_password(pw)
                u.save()
            tas_by_username[username] = u

        sections = {}
        for code, name in COURSES:
            course, _ = Course.objects.update_or_create(code=code, defaults={'name': name})
            sec, _ = ClassSection.objects.get_or_create(course=course, name='A', term=TERM)
            sections[code] = sec

        ta_assignments = {}
        for tid, full_name, course_code, username, pw, nip in TAS:
            ta_user = tas_by_username[username]
            # Pastikan setiap asdos demo hanya terikat pada satu mata kuliah demo sesuai spesifikasi
            TAAssignment.objects.filter(asdos=ta_user).exclude(section=sections[course_code]).delete()
            ta_assign, _ = TAAssignment.objects.get_or_create(asdos=ta_user, section=sections[course_code])
            ta_assignments[(course_code, username)] = ta_assign

        # Petakan 60 enrollment mahasiswa-kelas ke tepat 1 TAAssignment pembimbing
        for (course_code, ta_username), sid_list in TA_GROUPS.items():
            sec = sections[course_code]
            ta_assign = ta_assignments[(course_code, ta_username)]
            for sid in sid_list:
                Enrollment.objects.update_or_create(
                    student=students_by_id[sid],
                    section=sec,
                    defaults={'ta_assignment': ta_assign},
                )

        # Pastikan tiap mata kuliah demo memiliki minimal 1 kuis awal & 3 ruang ujian dummy
        ensure_default_exam_rooms()
        for code, sec in sections.items():
            if not sec.quizzes.exists():
                first_ta = next(tas_by_username[u] for _, _, c, u, _, _ in TAS if c == code)
                Quiz.objects.create(section=sec, title='Kuis 1', max_score=100, created_by=first_ta)

        # Tulis demo_credentials.csv (26 baris)
        csv_path = Path(opts['csv_path'])
        with csv_path.open('w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['ID', 'Full name', 'Username', 'Initial password', 'Role', 'NPM/NIP', 'Assigned course'])
            for sid, full_name, username, pw, npm in STUDENTS:
                w.writerow([sid, full_name, username, pw, 'student', npm, 'DDP, MD, KAL'])
            for tid, full_name, course_code, username, pw, nip in TAS:
                w.writerow([tid, full_name, username, pw, 'asdos', nip, course_code])

        self.stdout.write(self.style.SUCCESS(
            f'Data demo siap: {len(STUDENTS)} mahasiswa, {len(TAS)} asdos, {len(COURSES)} mata kuliah. '
            f'Kredensial awal ditulis ke {csv_path}'
        ))
