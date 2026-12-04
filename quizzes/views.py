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

from . import scan
from .forms import AnswerSheetForm, BatchScanForm, GradeForm, QuizForm, RubricItemForm, UploadForm
from .models import GradeRevision, Quiz, QuizDocument, RubricItem, RubricScore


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
    return render(request, 'quizzes/ta_classes.html', {'rows': rows})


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
            doc.original_file, doc.uploaded_by = f, request.user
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
        'quiz': quiz, 'rows': rows, 'form': form, 'counts': counts, 'q': q, 'status': status,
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
        data = scan.answer_sheet_pdf(quiz, students, pages_per_student=pages)
        log_activity(request.user, 'Unduh lembar QR', f'{quiz.title} ({len(students)} mahasiswa)')
        resp = HttpResponse(data, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="lembar-qr-kuis-{quiz.pk}.pdf"'
        return resp
    return render(request, 'quizzes/answer_sheets.html', {
        'quiz': quiz, 'form': form, 'student_count': len(students),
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
    return FileResponse(doc.original_file.open('rb'), content_type=ctype)
