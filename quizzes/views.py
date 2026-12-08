import mimetypes
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User, log_activity
from accounts.portal import allow_asdos, allow_student, require_portal
from academics.access import (
    can_ta_manage_student, filter_docs_for_ta, is_student_of, is_ta,
    require_ta, require_ta_for_student, section_for_ta, student_sections, ta_sections, ta_students,
)
from academics.models import ClassSection

from . import naming, scan, seating, seating_xlsx
from .forms import (
    AnswerSheetForm, BatchScanForm, GradeForm, QuestionPaperQRForm,
    QuizForm, RubricItemForm, SeatingGeneratorForm, UploadForm,
)
from .models import ExamRoom, GradeRevision, Quiz, QuizDocument, RubricItem, RubricScore, SeatingAssignment


def _pct(score, max_score):
    if score is None or not max_score:
        return None
    return float(score) / float(max_score) * 100


# ---------- Navigasi Umum Mahasiswa & Asdos ----------
@login_required
@require_portal('student')
def my_classes(request):
    sections = list(student_sections(request.user).annotate(quiz_count=Count('quizzes', distinct=True)))
    pub_docs = (QuizDocument.objects
                .filter(student=request.user, quiz__section__in=sections, is_published=True)
                .select_related('quiz'))
    by_sec = {}
    for d in pub_docs:
        by_sec.setdefault(d.quiz.section_id, []).append(d)
    rows = []
    for sec in sections:
        docs = by_sec.get(sec.pk, [])
        pcts = [p for p in (_pct(d.score, d.quiz.max_score) for d in docs) if p is not None]
        tas = [a.asdos for a in sec.ta_assignments.select_related('asdos')]
        rows.append({
            'section': sec,
            'published_count': len(docs),
            'avg_pct': (sum(pcts) / len(pcts)) if pcts else None,
            'tas': tas,
        })
    return render(request, 'quizzes/my_classes.html', {'rows': rows})


@login_required
@require_portal('student')
def student_archive(request):
    sections = student_sections(request.user)
    q = (request.GET.get('q') or '').strip()
    sec_id = request.GET.get('kelas') or ''
    docs = (QuizDocument.objects
            .filter(student=request.user, quiz__section__in=sections, is_published=True)
            .select_related('quiz__section__course')
            .prefetch_related('appeals')
            .order_by('-published_at', '-uploaded_at'))
    if q:
        docs = docs.filter(Q(quiz__title__icontains=q) | Q(quiz__section__course__name__icontains=q)
                           | Q(feedback__icontains=q))
    if sec_id.isdigit():
        docs = docs.filter(quiz__section_id=int(sec_id))
    page = Paginator(docs, 15).get_page(request.GET.get('page'))
    return render(request, 'quizzes/student_archive.html', {
        'page_obj': page, 'sections': sections, 'q': q, 'sec_id': sec_id,
    })


@login_required
@require_portal('student')
def student_stats(request):
    sections = list(student_sections(request.user))
    docs = list(QuizDocument.objects
                .filter(student=request.user, quiz__section__in=sections, is_published=True)
                .select_related('quiz__section__course')
                .order_by('quiz__created_at'))
    pcts = [p for p in (_pct(d.score, d.quiz.max_score) for d in docs) if p is not None]
    overall = {
        'n': len(pcts),
        'avg': sum(pcts) / len(pcts),
        'best': max(pcts),
        'worst': min(pcts),
    } if pcts else None

    per_sec = []
    for sec in sections:
        sdocs = [d for d in docs if d.quiz.section_id == sec.pk]
        spcts = [p for p in (_pct(d.score, d.quiz.max_score) for d in sdocs) if p is not None]
        per_sec.append({
            'section': sec,
            'count': len(sdocs),
            'avg': (sum(spcts) / len(spcts)) if spcts else None,
            'best': max(spcts) if spcts else None,
            'worst': min(spcts) if spcts else None,
        })

    return render(request, 'quizzes/student_stats.html', {
        'overall': overall, 'per_sec': per_sec, 'docs': docs,
    })


@login_required
@require_portal('student')
def grade_calculator(request):
    sections = student_sections(request.user)
    docs = list(QuizDocument.objects
                .filter(student=request.user, quiz__section__in=sections, is_published=True)
                .select_related('quiz__section__course'))
    for d in docs:
        d.pct = _pct(d.score, d.quiz.max_score) or 0
    return render(request, 'quizzes/calculator.html', {'documents': docs})


@login_required
@require_portal('asdos')
def ta_classes(request):
    sections = list(ta_sections(request.user).annotate(
        quiz_count=Count('quizzes', distinct=True),
    ))
    rows = []
    for sec in sections:
        students_qs = ta_students(request.user, sec)
        sec.student_count = students_qs.count()
        ungraded = QuizDocument.objects.filter(quiz__section=sec, student__in=students_qs, score__isnull=True).count()
        published = QuizDocument.objects.filter(quiz__section=sec, student__in=students_qs, is_published=True).count()
        tas = [a.asdos for a in sec.ta_assignments.select_related('asdos')]
        rows.append({
            'section': sec,
            'ungraded': ungraded,
            'published': published,
            'tas': tas,
        })
    is_tutorial_demo = False
    if not rows and request.GET.get('tutorial') == '1':
        from .tutorial import dummy_ta_class_row
        rows = [dummy_ta_class_row(request.user)]
        is_tutorial_demo = True
    return render(request, 'quizzes/ta_classes.html', {
        'rows': rows,
        'is_tutorial_demo': is_tutorial_demo,
    })


@login_required
@require_portal('asdos')
def ta_quizzes(request):
    sections = list(ta_sections(request.user))
    q = (request.GET.get('q') or '').strip()
    sec_id = request.GET.get('kelas') or ''
    quizzes = Quiz.objects.filter(section__in=sections).select_related('section__course', 'created_by').order_by('-created_at')
    if q:
        quizzes = quizzes.filter(Q(title__icontains=q) | Q(section__course__name__icontains=q))
    if sec_id.isdigit():
        quizzes = quizzes.filter(section_id=int(sec_id))
    page = Paginator(quizzes, 15).get_page(request.GET.get('page'))
    students_by_sec = {sec.pk: ta_students(request.user, sec) for sec in sections}
    for qz in page:
        st_qs = students_by_sec.get(qz.section_id, User.objects.none())
        docs = qz.documents.filter(student__in=st_qs)
        qz.doc_count = docs.count()
        qz.graded_count = docs.filter(score__isnull=False).count()
        qz.published_count = docs.filter(is_published=True).count()
    return render(request, 'quizzes/ta_quizzes.html', {
        'page_obj': page, 'sections': sections, 'q': q, 'sec_id': sec_id,
    })


@login_required
@require_portal('asdos')
def ta_archive(request):
    sections = ta_sections(request.user)
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    sec_id = request.GET.get('kelas') or ''
    docs = filter_docs_for_ta(
        request.user,
        QuizDocument.objects.select_related('quiz__section__course', 'student').order_by('-uploaded_at'),
    )
    if q:
        docs = docs.filter(
            Q(student__username__icontains=q) | Q(student__first_name__icontains=q)
            | Q(student__last_name__icontains=q) | Q(student__npm_nip__icontains=q)
            | Q(quiz__title__icontains=q)
        )
    if status == 'ungraded':
        docs = docs.filter(score__isnull=True)
    elif status == 'graded':
        docs = docs.filter(score__isnull=False, is_published=False)
    elif status == 'published':
        docs = docs.filter(is_published=True)
    if sec_id.isdigit():
        docs = docs.filter(quiz__section_id=int(sec_id))
    page = Paginator(docs, 20).get_page(request.GET.get('page'))
    return render(request, 'quizzes/ta_archive.html', {
        'page_obj': page, 'sections': sections, 'q': q, 'status': status, 'sec_id': sec_id,
    })


# ---------- Sisi kelas & kuis ----------
@login_required
def section_detail(request, section_id):
    """Daftar kuis di satu kelas (asdos: kelola, mahasiswa: arsip yang sudah dipublikasikan)."""
    section = get_object_or_404(ClassSection.objects.select_related('course'), pk=section_id)
    if allow_asdos(request) and is_ta(request.user, section):
        students_qs = ta_students(request.user, section)
        quizzes = list(section.quizzes.all())
        for qz in quizzes:
            docs = qz.documents.filter(student__in=students_qs)
            qz.doc_count = docs.count()
            qz.graded_count = docs.filter(score__isnull=False).count()
            qz.published_count = docs.filter(is_published=True).count()
        students = list(students_qs)
        tas = User.objects.filter(ta_assignments__section=section).order_by('username')
        return render(request, 'quizzes/section_ta.html', {
            'section': section, 'quizzes': quizzes, 'students': students, 'tas': tas,
        })
    if allow_student(request) and is_student_of(request.user, section):
        docs = (QuizDocument.objects.filter(student=request.user, quiz__section=section, is_published=True)
                .select_related('quiz').prefetch_related('appeals'))
        docs = list(docs)
        for d in docs:
            d.pct = float(d.score) / float(d.quiz.max_score) * 100 if d.score is not None else 0
        pcts = [d.pct for d in docs]
        stats = {'avg': sum(pcts) / len(pcts), 'best': max(pcts), 'worst': min(pcts)} if pcts else None
        return render(request, 'quizzes/section_student.html', {'section': section, 'documents': docs, 'stats': stats})
    raise PermissionDenied


@login_required
@require_portal('asdos')
def quiz_create(request, section_id):
    section = section_for_ta(request.user, section_id)
    form = QuizForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        quiz = form.save(commit=False)
        quiz.section, quiz.created_by = section, request.user
        quiz.save()
        log_activity(request.user, 'Buat kuis', f'{quiz.title} ({section})')
        messages.success(request, 'Kuis berhasil dibuat.')
        return redirect('quiz_detail', quiz.pk)
    return render(request, 'quizzes/quiz_form.html', {'form': form, 'section': section})


@login_required
@require_portal('asdos')
def quiz_detail(request, quiz_id):
    """Halaman kerja asdos: unggah lembar, cari/filter, lihat status tiap mahasiswa."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    form = UploadForm(request.POST or None, request.FILES or None, section=quiz.section, ta_user=request.user)
    if request.method == 'POST' and form.is_valid():
        student, f = form.cleaned_data['student'], form.cleaned_data['file']
        doc, created = QuizDocument.objects.get_or_create(
            quiz=quiz, student=student, defaults={'original_file': f, 'uploaded_by': request.user})
        if not created:  # ganti file lama; nilai & status tetap
            doc.original_file.delete(save=False)
            doc.uploaded_by = request.user
            doc.original_file = f
            doc.save()
        log_activity(request.user, 'Unggah dokumen', f'{quiz.title} - {student.username}')
        messages.success(request, f'Lembar {student.display_name} berhasil diunggah.')
        return redirect('quiz_detail', quiz.pk)

    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    docs = {d.student_id: d for d in quiz.documents.select_related('student')}
    students = list(ta_students(request.user, quiz.section))
    all_rows = [(s, docs.get(s.pk)) for s in students]

    counts = {
        'total': len(all_rows),
        'uploaded': sum(1 for _, d in all_rows if d is not None),
        'graded': sum(1 for _, d in all_rows if d is not None and d.score is not None),
        'published': sum(1 for _, d in all_rows if d is not None and d.is_published),
    }

    rows = []
    q_low = q.lower()
    for s, d in all_rows:
        if q_low and not (q_low in (s.npm_nip or '').lower() or q_low in s.display_name.lower() or q_low in s.username.lower()):
            continue
        if status == 'missing' and d is not None:
            continue
        if status == 'ungraded' and (d is None or d.score is not None):
            continue
        if status == 'graded' and (d is None or d.score is None or d.is_published):
            continue
        if status == 'published' and (d is None or not d.is_published):
            continue
        rows.append((s, d))

    return render(request, 'quizzes/quiz_detail.html', {
        'quiz': quiz, 'rows': rows, 'form': form, 'batch_form': BatchScanForm(),
        'counts': counts, 'q': q, 'status': status,
        'assignment_folder': naming.assignment_folder_name(quiz),
        'rubric_count': quiz.rubric_items.count(),
    })


@login_required
@require_portal('asdos')
def quiz_rubric(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    form = RubricItemForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        item = form.save(commit=False)
        item.quiz = quiz
        item.order = quiz.rubric_items.count() + 1
        item.save()
        log_activity(request.user, 'Tambah rubrik', f'{quiz.title}: {item.title}')
        messages.success(request, f'Komponen rubrik "{item.title}" ditambahkan.')
        return redirect('quiz_rubric', quiz.pk)
    items = list(quiz.rubric_items.all())
    total_points = sum((i.max_points for i in items), Decimal('0'))
    return render(request, 'quizzes/rubric.html', {
        'quiz': quiz, 'items': items, 'form': form, 'total_points': total_points,
    })


@login_required
@require_portal('asdos')
@require_POST
def rubric_delete(request, item_id):
    item = get_object_or_404(RubricItem.objects.select_related('quiz__section'), pk=item_id)
    require_ta(request.user, item.quiz.section)
    quiz_id = item.quiz_id
    title = item.title
    item.delete()
    log_activity(request.user, 'Hapus rubrik', f'{item.quiz.title}: {title}')
    messages.info(request, f'Komponen "{title}" dihapus.')
    return redirect('quiz_rubric', quiz_id)


@login_required
@require_portal('asdos')
def quiz_answer_sheets(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    form = AnswerSheetForm(request.GET or None)
    pages = 1
    if form.is_valid():
        pages = form.cleaned_data['pages_per_student']
    students = list(ta_students(request.user, quiz.section))
    if request.GET.get('unduh') == '1':
        if not students:
            messages.error(request, 'Belum ada mahasiswa terdaftar di kelas ini.')
            return redirect('quiz_detail', quiz.pk)
        data = scan.answer_sheet_pdf(quiz, students, pages_per_student=pages, ta_user=request.user)
        log_activity(request.user, 'Unduh lembar QR', f'{quiz.title} ({len(students)} mahasiswa)')
        resp = HttpResponse(data, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="{naming.qr_sheets_name(quiz)}.pdf"'
        return resp
    return redirect('quiz_question_paper_qr', quiz.pk)


@login_required
@require_portal('asdos')
def quiz_question_paper_qr(request, quiz_id):
    """Khusus Asisten Dosen: tanamkan kode QR pengenal mahasiswa ke dalam file kertas soal."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    all_students = list(ta_students(request.user, quiz.section))
    form = QuestionPaperQRForm(
        request.POST or None,
        request.FILES or None,
        section=quiz.section,
        ta_user=request.user,
    )
    assign_folder = naming.assignment_folder_name(quiz)
    preview_rows = [
        {
            'student': st,
            'ta_code': naming.get_ta_code(quiz.section, st, uploader=request.user, fallback_user=quiz.created_by),
            'filename': naming.formatted_paper_filename(quiz, st, uploader=request.user, ext='.pdf'),
            'folder': f'{assign_folder}/{naming.student_folder_name(st)}',
        }
        for st in all_students
    ]

    if request.method == 'POST' and form.is_valid():
        selected = list(form.cleaned_data['students'])
        target_students = selected if selected else all_students
        if not target_students:
            messages.error(request, 'Belum ada mahasiswa bimbingan terdaftar di kelas ini.')
            return redirect('quiz_detail', quiz.pk)

        paper_file = form.cleaned_data['question_paper']
        source_bytes = paper_file.read()
        position = form.cleaned_data['qr_position']
        stamp_pages = form.cleaned_data['stamp_pages']
        output_format = form.cleaned_data['output_format']

        qr_base_name = naming.qr_sheets_name(quiz)
        try:
            if output_format == 'zip':
                payload_bytes = scan.question_paper_qr_zip(
                    quiz, source_bytes, paper_file.name, target_students,
                    ta_user=request.user, position=position, stamp_pages=stamp_pages,
                )
                content_type = 'application/zip'
                download_name = f'{qr_base_name}.zip'
            else:
                payload_bytes = scan.question_paper_qr_pdf(
                    quiz, source_bytes, paper_file.name, target_students,
                    ta_user=request.user, position=position, stamp_pages=stamp_pages,
                )
                content_type = 'application/pdf'
                download_name = f'{qr_base_name}.pdf'
        except Exception:
            form.add_error('question_paper', 'File kertas soal tidak dapat dibaca. Pastikan file PDF/gambar valid dan tidak terenkripsi.')
        else:
            log_activity(
                request.user,
                'Generate QR kertas soal',
                f'{quiz.title} ({len(target_students)} mahasiswa, posisi={position}, format={output_format})',
            )
            resp = HttpResponse(payload_bytes, content_type=content_type)
            resp['Content-Disposition'] = f'attachment; filename="{download_name}"'
            return resp

    return render(request, 'quizzes/question_paper_qr.html', {
        'quiz': quiz,
        'form': form,
        'blank_form': AnswerSheetForm(),
        'student_count': len(all_students),
        'preview_rows': preview_rows,
        'assignment_folder': assign_folder,
    })


@login_required
@require_portal('asdos')
def quiz_export_sorted_zip(request, quiz_id):
    """Unduh seluruh lembar jawaban tersortir (folder tugas -> folder mahasiswa -> Nama_NPM_KodeAsdos)."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    students_qs = ta_students(request.user, quiz.section)
    docs = list(
        quiz.documents
        .filter(student__in=students_qs)
        .select_related('student', 'uploaded_by', 'quiz__section__course')
        .order_by('student__npm_nip', 'student__username')
    )
    if not docs:
        messages.info(request, 'Belum ada dokumen mahasiswa yang diunggah untuk kuis ini.')
        return redirect('quiz_detail', quiz.pk)
    data = scan.export_sorted_papers_zip(quiz, docs)
    assign_folder = naming.assignment_folder_name(quiz)
    log_activity(request.user, 'Unduh folder tersortir', f'{quiz.title} ({len(docs)} dokumen)')
    resp = HttpResponse(data, content_type='application/zip')
    resp['Content-Disposition'] = f'attachment; filename="{assign_folder}.zip"'
    return resp


@login_required
@require_portal('asdos')
def quiz_seating(request, quiz_id):
    """Khusus Asisten Dosen: halaman Persiapan Kuis (generator denah tempat duduk 3 ruang,
    akses Kertas Kuis Ber-QR, dan Rubrik). Kursi pada denah hanya berisi roll number mahasiswa."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    rooms = seating.ensure_default_exam_rooms()
    students = list(ta_students(request.user, quiz.section))
    seating.ensure_student_roll_numbers(students)

    rooms_qs = ExamRoom.objects.all().order_by('code')
    form = SeatingGeneratorForm(request.POST or None, rooms_qs=rooms_qs)
    if request.method == 'POST' and form.is_valid():
        try:
            created = seating.generate_seating(
                quiz,
                rooms=form.cleaned_data['rooms'],
                students=students,
                assigned_by=request.user,
                order_mode=form.cleaned_data['order_mode'],
                distribution=form.cleaned_data['distribution'],
                spacing=form.cleaned_data['spacing'],
            )
        except ValueError as err:
            form.add_error(None, str(err))
        else:
            messages.success(
                request,
                f'Denah tempat duduk berhasil dibuat untuk {len(created)} mahasiswa.',
            )
            return redirect(request.path)

    student_ids = [s.pk for s in students]
    assignments = list(
        SeatingAssignment.objects
        .filter(quiz=quiz, student_id__in=student_ids)
        .select_related('room', 'student')
        .order_by('room__code', 'seat_number')
    )
    by_student = {a.student_id: a for a in assignments}
    roster_rows = [{'student': st, 'assignment': by_student.get(st.pk)} for st in students]
    room_grids = seating.build_room_grids(quiz, rooms=rooms, only_student_ids=student_ids)

    return render(request, 'quizzes/seating.html', {
        'quiz': quiz,
        'form': form,
        'rooms': rooms,
        'room_grids': room_grids,
        'occupied_rooms': [rg for rg in room_grids if rg['occupied_count'] > 0],
        'roster_rows': roster_rows,
        'has_assignments': bool(assignments),
        'assigned_count': len(assignments),
        'student_count': len(students),
        'rubric_count': quiz.rubric_items.count(),
        'excel_filename': f'{naming.assignment_folder_name(quiz)}_DenahDuduk.xlsx',
    })


quiz_prepare = quiz_seating


@login_required
@require_portal('asdos')
def quiz_seating_pdf(request, quiz_id):
    """Unduh denah ruang ujian (PDF cetak). Kursi hanya memuat roll number mahasiswa."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    rooms = seating.ensure_default_exam_rooms()
    student_ids = list(ta_students(request.user, quiz.section).values_list('pk', flat=True))
    room_grids = [
        rg for rg in seating.build_room_grids(quiz, rooms=rooms, only_student_ids=student_ids)
        if rg['occupied_count'] > 0
    ]
    if not room_grids:
        messages.info(request, 'Belum ada denah tempat duduk yang dibuat untuk kuis ini.')
        return redirect('quiz_seating', quiz.pk)
    data = seating.seating_floorplan_pdf(quiz, room_grids)
    assign_folder = naming.assignment_folder_name(quiz)
    log_activity(request.user, 'Unduh PDF denah duduk', f'{quiz.title} ({len(room_grids)} ruang)')
    resp = HttpResponse(data, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{assign_folder}_DenahDuduk.pdf"'
    return resp


@login_required
@require_portal('asdos')
def quiz_seating_xlsx(request, quiz_id):
    """Unduh denah ruang ujian dalam format Excel (.xlsx): 1 sheet visual per ruang (kursi hanya roll number)
    + 1 sheet Daftar Asdos (referensi roll number mahasiswa bimbingan)."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    rooms = seating.ensure_default_exam_rooms()
    student_ids = list(ta_students(request.user, quiz.section).values_list('pk', flat=True))
    room_grids = [
        rg for rg in seating.build_room_grids(quiz, rooms=rooms, only_student_ids=student_ids)
        if rg['occupied_count'] > 0
    ]
    if not room_grids:
        messages.info(request, 'Belum ada denah tempat duduk yang dibuat untuk kuis ini.')
        return redirect('quiz_seating', quiz.pk)
    assignments = list(
        SeatingAssignment.objects
        .filter(quiz=quiz, student_id__in=student_ids)
        .select_related('room', 'student')
        .order_by('room__code', 'seat_number')
    )
    data = seating_xlsx.seating_floorplan_xlsx(quiz, room_grids, assignments=assignments)
    assign_folder = naming.assignment_folder_name(quiz)
    log_activity(request.user, 'Unduh Excel denah duduk', f'{quiz.title} ({len(room_grids)} ruang)')
    resp = HttpResponse(
        data,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="{assign_folder}_DenahDuduk.xlsx"'
    return resp


@login_required
@require_portal('student')
def student_quiz_seating(request, quiz_id):
    """Mahasiswa hanya melihat ruang & kursi miliknya (denah hanya berisi roll number tanpa nama)."""
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    if not is_student_of(request.user, quiz.section):
        raise PermissionDenied
    my_assignment = SeatingAssignment.objects.filter(quiz=quiz, student=request.user).select_related('room').first()
    room_grid = None
    if my_assignment:
        grids = seating.build_room_grids(quiz, rooms=[my_assignment.room], highlight_student_id=request.user.pk)
        room_grid = grids[0] if grids else None
    return render(request, 'quizzes/student_seating.html', {
        'quiz': quiz,
        'assignment': my_assignment,
        'room_grid': room_grid,
    })


@login_required
@require_portal('asdos')
def quiz_scan_import(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    form = BatchScanForm(request.POST or None, request.FILES or None)
    summary = None
    unassigned = []
    by_filename = []
    if request.method == 'POST' and form.is_valid():
        uploaded = [(f.name, f.read()) for f in form.cleaned_data['files']]
        replace = form.cleaned_data['replace_existing']
        result, opened = scan.split_uploads(quiz, uploaded, ta_user=request.user)
        try:
            summary = scan.apply_split(quiz, result, opened, request.user, replace=replace)
        finally:
            for d in opened.values():
                d.close()
        unassigned = result.unassigned
        by_filename = result.by_filename
        total_saved = len(summary['created']) + len(summary['replaced'])
        if total_saved:
            messages.success(request, f'Impor selesai: {total_saved} dokumen mahasiswa berhasil diproses.')
        elif unassigned:
            messages.warning(request, 'Tidak ada halaman yang berhasil dikenali otomatis.')
        else:
            messages.info(request, 'Semua mahasiswa pada hasil pindai sudah memiliki dokumen (centang opsi timpa jika ingin mengganti).')
    return render(request, 'quizzes/scan_import.html', {
        'quiz': quiz, 'form': form, 'summary': summary,
        'unassigned': unassigned, 'by_filename': by_filename,
        'assignment_folder': naming.assignment_folder_name(quiz),
    })


@login_required
@require_portal('asdos')
def grade_document(request, doc_id):
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section__course', 'student'), pk=doc_id)
    require_ta_for_student(request.user, doc.quiz.section, doc.student)
    rubric_items = list(doc.quiz.rubric_items.all())
    existing_rubric = {rs.item_id: rs.points for rs in doc.rubric_scores.all()}

    form = GradeForm(request.POST or None, document=doc,
                     initial={'score': doc.score, 'feedback': doc.feedback})
    if request.method == 'POST' and form.is_valid():
        new = form.cleaned_data['score']
        if doc.score != new:
            source = GradeRevision.Source.INITIAL if doc.score is None else GradeRevision.Source.TA
            reason = form.cleaned_data['reason'] or (
                'Input nilai awal' if source == GradeRevision.Source.INITIAL else 'Koreksi oleh asdos'
            )
            GradeRevision.objects.create(
                document=doc, old_score=doc.score, new_score=new,
                reason=reason, source=source, revised_by=request.user,
            )
            log_activity(request.user, 'Ubah nilai', f'{doc} : {doc.score} -> {new}')

        # Simpan rincian rubrik bila tersedia
        for item in rubric_items:
            raw = request.POST.get(f'rubric_{item.pk}', '').strip()
            if raw == '':
                continue
            try:
                pts = max(Decimal('0'), min(item.max_points, Decimal(raw)))
            except InvalidOperation:
                continue
            RubricScore.objects.update_or_create(document=doc, item=item, defaults={'points': pts})

        doc.score, doc.feedback = new, form.cleaned_data['feedback']
        doc.save(update_fields=['score', 'feedback'])
        if request.POST.get('publish_now') == '1' and not doc.is_published:
            doc.publish()
            log_activity(request.user, 'Publikasi nilai', str(doc))
            messages.success(request, 'Nilai disimpan dan dipublikasikan ke mahasiswa.')
        else:
            messages.success(request, 'Nilai disimpan.')
        return redirect('quiz_detail', doc.quiz_id)

    rubric_rows = [{'item': item, 'points': existing_rubric.get(item.pk, '')} for item in rubric_items]
    return render(request, 'quizzes/grade_form.html', {
        'doc': doc, 'form': form, 'rubric_rows': rubric_rows,
    })


@login_required
@require_portal('asdos')
@require_POST
def publish_document(request, doc_id):
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section', 'student'), pk=doc_id)
    require_ta_for_student(request.user, doc.quiz.section, doc.student)
    if doc.score is None:
        messages.error(request, 'Isi nilai terlebih dahulu sebelum dipublikasikan.')
    else:
        doc.publish()
        log_activity(request.user, 'Publikasi nilai', str(doc))
        messages.success(request, 'Hasil dipublikasikan ke mahasiswa.')
    return redirect('quiz_detail', doc.quiz_id)


@login_required
@require_portal('asdos')
@require_POST
def publish_all(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    require_ta(request.user, quiz.section)
    pending = quiz.documents.filter(student__in=ta_students(request.user, quiz.section), is_published=False, score__isnull=False)
    n = 0
    for d in pending:
        d.publish()
        n += 1
    log_activity(request.user, 'Publikasi nilai', f'{quiz.title}: {n} dokumen')
    messages.success(request, f'{n} hasil dipublikasikan.')
    return redirect('quiz_detail', quiz.pk)


# ---------- Penyajian file (dengan otorisasi) ----------
@login_required
def document_file(request, doc_id):
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section', 'student'), pk=doc_id)
    allowed = (allow_asdos(request) and can_ta_manage_student(request.user, doc.quiz.section, doc.student)) or (
        allow_student(request) and doc.student_id == request.user.pk and doc.is_published)
    if not allowed:
        raise PermissionDenied
    ctype = mimetypes.guess_type(doc.original_file.name)[0] or 'application/octet-stream'
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        doc.original_file.open('rb'),
        content_type=ctype,
        as_attachment=as_attachment,
        filename=doc.formatted_filename,
    )
