"""Data contoh (dummy) dan view simulasi untuk Tutorial Asisten Dosen.

Semua view di modul ini bersifat read-only / non-destruktif agar tutorial dapat
dijalankan oleh Asisten Dosen mana pun meskipun belum memiliki kelas, kuis,
atau pengajuan banding di database.
"""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from academics.access import filter_appeals_for_ta, ta_sections
from accounts.portal import require_portal
from appeals.forms import ReviewForm
from appeals.models import Appeal
from quizzes import naming, seating
from quizzes.forms import (
    AnswerSheetForm, BatchScanForm, QuestionPaperQRForm,
    QuizForm, SeatingGeneratorForm, UploadForm,
)
from quizzes.models import ExamRoom, GradeRevision, Quiz


def _demo_students():
    return [
        SimpleNamespace(
            pk=9001, username='mhs_demo1', first_name='Adrian', last_name='Pratama',
            display_name='Adrian Pratama', npm_nip='2606800001', roll_number='R001',
        ),
        SimpleNamespace(
            pk=9002, username='mhs_demo2', first_name='Nadia', last_name='Maharani',
            display_name='Nadia Maharani', npm_nip='2606800002', roll_number='R002',
        ),
        SimpleNamespace(
            pk=9003, username='mhs_demo3', first_name='Rizky', last_name='Hakim',
            display_name='Rizky Hakim', npm_nip='2606800003', roll_number='R003',
        ),
    ]


def _demo_section(ta_user):
    course = SimpleNamespace(pk=9001, code='DDP', name='Dasar-Dasar Pemrograman')
    section = SimpleNamespace(
        pk=9001,
        course=course,
        name='A',
        term='Gasal 2026/2027',
        student_count=3,
        quiz_count=1,
    )
    return section


def _demo_quiz(section):
    return SimpleNamespace(
        pk=9001,
        section=section,
        section_id=section.pk,
        title='Kuis 1 (Contoh Tutorial)',
        max_score=Decimal('100.00'),
        created_at=timezone.now() - timedelta(days=2),
        doc_count=2,
        graded_count=1,
        published_count=1,
    )


def build_tutorial_urls(user):
    """Kembalikan URL tiap target halaman tutorial (pakai data nyata jika ada, atau demo)."""
    secs = list(ta_sections(user).order_by('course__code', 'name'))
    first_quiz = (
        Quiz.objects.filter(section__in=secs)
        .select_related('section')
        .order_by('-created_at')
        .first()
        if secs else None
    )
    first_sec = first_quiz.section if first_quiz else (secs[0] if secs else None)
    pending_appeal = (
        filter_appeals_for_ta(user, Appeal.objects.filter(status=Appeal.Status.PENDING))
        .order_by('-created_at')
        .first()
    )

    ta_classes_url = reverse('ta_classes')
    if first_sec is None:
        ta_classes_url += '?tutorial=1'

    appeal_list_url = reverse('appeal_list')
    if pending_appeal is None:
        appeal_list_url += '?tutorial=1'

    return {
        'profile': reverse('user_profile'),
        'ta_classes': ta_classes_url,
        'section_detail': (
            reverse('section_detail', args=[first_sec.pk])
            if first_sec else reverse('tutorial_demo_section')
        ),
        'quiz_create': (
            reverse('quiz_create', args=[first_sec.pk])
            if first_sec else reverse('tutorial_demo_quiz_create')
        ),
        'quiz_prepare': (
            reverse('quiz_prepare', args=[first_quiz.pk])
            if first_quiz else reverse('tutorial_demo_quiz_prepare')
        ),
        'quiz_qr': (
            reverse('quiz_question_paper_qr', args=[first_quiz.pk])
            if first_quiz else reverse('tutorial_demo_quiz_qr')
        ),
        'quiz_detail': (
            reverse('quiz_detail', args=[first_quiz.pk])
            if first_quiz else reverse('tutorial_demo_quiz_detail')
        ),
        'appeal_list': appeal_list_url,
        'review_appeal': (
            reverse('review_appeal', args=[pending_appeal.pk])
            if pending_appeal else reverse('tutorial_demo_appeal_review')
        ),
    }


def dummy_ta_class_row(ta_user):
    section = _demo_section(ta_user)
    return {
        'section': section,
        'ungraded': 1,
        'published': 1,
        'tas': [ta_user],
        'tutorial_section_url': reverse('tutorial_demo_section'),
        'tutorial_create_url': reverse('tutorial_demo_quiz_create'),
    }


def dummy_appeal_row(ta_user):
    section = _demo_section(ta_user)
    quiz = _demo_quiz(section)
    student = _demo_students()[0]
    doc = SimpleNamespace(
        pk=9001,
        quiz=quiz,
        quiz_id=quiz.pk,
        score=Decimal('78.00'),
        student=student,
    )
    return SimpleNamespace(
        pk=9001,
        student=student,
        document=doc,
        document_id=doc.pk,
        reason='Nomor 2 bagian kompleksitas waktu sudah sesuai pembahasan kelas, mohon diperiksa kembali.',
        status=Appeal.Status.PENDING,
        created_at=timezone.now() - timedelta(hours=3),
        tutorial_review_url=reverse('tutorial_demo_appeal_review'),
    )


@login_required
@require_portal('asdos')
def tutorial_demo_section(request):
    section = _demo_section(request.user)
    quiz = _demo_quiz(section)
    students = _demo_students()
    return render(request, 'quizzes/section_ta.html', {
        'section': section,
        'quizzes': [quiz],
        'students': students,
        'tas': [request.user],
        'is_tutorial_demo': True,
        'tutorial_create_url': reverse('tutorial_demo_quiz_create'),
        'tutorial_prepare_url': reverse('tutorial_demo_quiz_prepare'),
        'tutorial_detail_url': reverse('tutorial_demo_quiz_detail'),
    })


@login_required
@require_portal('asdos')
def tutorial_demo_quiz_create(request):
    section = _demo_section(request.user)
    if request.method == 'POST':
        messages.info(request, _('Mode tutorial: formulir ini menggunakan data contoh sehingga tidak membuat kuis sungguhan.'))
        return redirect('tutorial_demo_quiz_create')
    return render(request, 'quizzes/quiz_form.html', {
        'form': QuizForm(initial={'title': 'Kuis 2', 'max_score': 100}),
        'section': section,
        'is_tutorial_demo': True,
        'tutorial_back_url': reverse('tutorial_demo_section'),
    })


@login_required
@require_portal('asdos')
def tutorial_demo_quiz_prepare(request):
    section = _demo_section(request.user)
    quiz = _demo_quiz(section)
    students = _demo_students()
    rooms = seating.ensure_default_exam_rooms()
    if request.method == 'POST':
        messages.info(request, _('Mode tutorial: tombol Generate hanya simulasi pada data contoh.'))
        return redirect('tutorial_demo_quiz_prepare')

    rooms_qs = ExamRoom.objects.all().order_by('code')
    form = SeatingGeneratorForm(rooms_qs=rooms_qs)
    demo_room = rooms[0]
    roster_rows = [
        {
            'student': st,
            'assignment': SimpleNamespace(room=demo_room, seat_number=idx),
        }
        for idx, st in enumerate(students, start=1)
    ]
    occupied_rooms = [{'room': demo_room, 'occupied_count': len(students)}]
    return render(request, 'quizzes/seating.html', {
        'quiz': quiz,
        'form': form,
        'rooms': rooms,
        'room_grids': [],
        'occupied_rooms': occupied_rooms,
        'roster_rows': roster_rows,
        'has_assignments': True,
        'assigned_count': len(students),
        'student_count': len(students),
        'rubric_count': 3,
        'excel_filename': 'DDP_A_Kuis1Contoh_DenahDuduk.xlsx',
        'is_tutorial_demo': True,
        'tutorial_back_url': reverse('tutorial_demo_section'),
        'tutorial_qr_url': reverse('tutorial_demo_quiz_qr'),
    })


@login_required
@require_portal('asdos')
def tutorial_demo_quiz_qr(request):
    section = _demo_section(request.user)
    quiz = _demo_quiz(section)
    students = _demo_students()
    ta_code = (getattr(request.user, 'ta_code', None) or 'TA').upper()
    if request.method == 'POST':
        messages.info(request, _('Mode tutorial: pratinjau generator QR tidak mengunduh file sungguhan.'))
        return redirect('tutorial_demo_quiz_qr')

    assign_folder = 'DDP_A_Kuis1Contoh'
    preview_rows = [
        {
            'student': st,
            'ta_code': ta_code,
            'filename': f'{naming.sanitize_name(st.display_name)}_{st.npm_nip}_{ta_code}.pdf',
            'folder': f'{assign_folder}/{naming.sanitize_name(st.display_name)}_{st.npm_nip}',
        }
        for st in students
    ]
    return render(request, 'quizzes/question_paper_qr.html', {
        'quiz': quiz,
        'form': QuestionPaperQRForm(),
        'blank_form': AnswerSheetForm(),
        'student_count': len(students),
        'preview_rows': preview_rows,
        'assignment_folder': assign_folder,
        'is_tutorial_demo': True,
        'tutorial_back_url': reverse('tutorial_demo_quiz_prepare'),
    })


@login_required
@require_portal('asdos')
def tutorial_demo_quiz_detail(request):
    section = _demo_section(request.user)
    quiz = _demo_quiz(section)
    students = _demo_students()
    ta_code = (getattr(request.user, 'ta_code', None) or 'TA').upper()
    if request.method == 'POST':
        messages.info(request, _('Mode tutorial: unggahan contoh tidak menyimpan file ke server.'))
        return redirect('tutorial_demo_quiz_detail')

    rows = [
        (
            students[0],
            SimpleNamespace(
                pk=9001,
                quiz_id=quiz.pk,
                student=students[0],
                score=Decimal('85.00'),
                score_pct=85.0,
                is_published=True,
                status_key='published',
                formatted_filename=f'AdrianPratama_{students[0].npm_nip}_{ta_code}.pdf',
                folder_path=f'quiz_docs/DDP_A_Kuis1Contoh/AdrianPratama_{students[0].npm_nip}',
            ),
        ),
        (
            students[1],
            SimpleNamespace(
                pk=9002,
                quiz_id=quiz.pk,
                student=students[1],
                score=None,
                score_pct=None,
                is_published=False,
                status_key='ungraded',
                formatted_filename=f'NadiaMaharani_{students[1].npm_nip}_{ta_code}.pdf',
                folder_path=f'quiz_docs/DDP_A_Kuis1Contoh/NadiaMaharani_{students[1].npm_nip}',
            ),
        ),
        (students[2], None),
    ]
    upload_form = UploadForm(section=None)
    upload_form.fields['student'] = forms.ChoiceField(
        label=_('Mahasiswa'),
        choices=[('', '— Pilih mahasiswa —')] + [
            (str(st.pk), f'{st.npm_nip} - {st.display_name}') for st in students
        ],
    )
    return render(request, 'quizzes/quiz_detail.html', {
        'quiz': quiz,
        'rows': rows,
        'form': upload_form,
        'batch_form': BatchScanForm(),
        'counts': {'total': 3, 'uploaded': 2, 'graded': 1, 'published': 1},
        'q': '',
        'status': '',
        'assignment_folder': 'DDP_A_Kuis1Contoh',
        'rubric_count': 3,
        'is_tutorial_demo': True,
        'tutorial_back_url': reverse('tutorial_demo_section'),
    })


@login_required
@require_portal('asdos')
def tutorial_demo_appeal_review(request):
    appeal = dummy_appeal_row(request.user)
    doc = appeal.document
    if request.method == 'POST':
        messages.info(request, _('Mode tutorial: keputusan banding contoh tidak disimpan ke database.'))
        return redirect('tutorial_demo_appeal_review')

    revisions = [
        SimpleNamespace(
            source=GradeRevision.Source.INITIAL,
            created_at=timezone.now() - timedelta(days=1),
            old_score=None,
            new_score=Decimal('75.00'),
            reason='Input nilai awal',
        ),
        SimpleNamespace(
            source=GradeRevision.Source.TA,
            created_at=timezone.now() - timedelta(hours=10),
            old_score=Decimal('75.00'),
            new_score=Decimal('78.00'),
            reason='Penyesuaian poin nomor 1',
        ),
    ]
    doc.revisions = SimpleNamespace(all=revisions)
    form = ReviewForm(document=doc)
    return render(request, 'appeals/review_form.html', {
        'appeal': appeal,
        'doc': doc,
        'form': form,
        'is_tutorial_demo': True,
        'tutorial_back_url': reverse('appeal_list') + '?tutorial=1',
    })
