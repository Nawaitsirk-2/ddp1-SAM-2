from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import log_activity
from accounts.portal import allow_asdos, allow_student, require_portal
from academics.access import filter_appeals_for_ta, require_ta_for_student
from quizzes.models import GradeRevision, QuizDocument

from .forms import AppealForm, ReviewForm
from .models import Appeal


@login_required
@require_portal('student')
def submit_appeal(request, doc_id):
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section__course'), pk=doc_id)
    # Hanya pemilik dokumen, dan hanya jika hasilnya sudah dipublikasikan.
    if doc.student_id != request.user.pk or not doc.is_published:
        raise PermissionDenied
    if doc.appeals.filter(status=Appeal.Status.PENDING).exists():
        messages.warning(request, 'Banding Anda untuk kuis ini masih menunggu keputusan.')
        return redirect('section_detail', doc.quiz.section_id)
    form = AppealForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        Appeal.objects.create(document=doc, student=request.user, reason=form.cleaned_data['reason'])
        log_activity(request.user, 'Ajukan banding', str(doc))
        messages.success(request, 'Banding berhasil diajukan.')
        return redirect('section_detail', doc.quiz.section_id)
    return render(request, 'appeals/appeal_form.html', {'doc': doc, 'form': form})


@login_required
def appeal_list(request):
    """Asdos: banding dari kelas yang diampu. Mahasiswa: banding miliknya."""
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()

    has_ta = allow_asdos(request)
    has_student = allow_student(request)
    mine = (Appeal.objects.filter(student=request.user).select_related('document__quiz__section__course', 'reviewed_by')
            if has_student else Appeal.objects.none())
    to_review = (filter_appeals_for_ta(request.user, Appeal.objects.all())
                 .select_related('document__quiz__section__course', 'student', 'reviewed_by')
                 if has_ta else Appeal.objects.none())

    if q:
        mine = mine.filter(Q(document__quiz__title__icontains=q) | Q(reason__icontains=q))
        to_review = to_review.filter(
            Q(document__quiz__title__icontains=q) | Q(student__first_name__icontains=q)
            | Q(student__username__icontains=q) | Q(student__npm_nip__icontains=q)
            | Q(reason__icontains=q)
        )
    if status in (Appeal.Status.PENDING, Appeal.Status.APPROVED, Appeal.Status.REJECTED):
        mine = mine.filter(status=status)
        to_review = to_review.filter(status=status)

    is_tutorial_demo = False
    if has_ta and request.GET.get('tutorial') == '1' and not to_review.exists():
        from quizzes.tutorial import dummy_appeal_row
        to_review = [dummy_appeal_row(request.user)]
        is_tutorial_demo = True

    return render(request, 'appeals/appeal_list.html', {
        'mine': mine,
        'to_review': to_review,
        'has_ta': has_ta,
        'has_student': has_student,
        'q': q,
        'status': status,
        'is_tutorial_demo': is_tutorial_demo,
    })


@login_required
@require_portal('asdos')
def review_appeal(request, appeal_id):
    appeal = get_object_or_404(Appeal.objects.select_related('document__quiz__section__course', 'student'), pk=appeal_id)
    doc = appeal.document
    require_ta_for_student(request.user, doc.quiz.section, doc.student)
    if appeal.status != Appeal.Status.PENDING:
        messages.info(request, 'Banding ini sudah diputuskan.')
        return redirect('appeal_list')
    form = ReviewForm(request.POST or None, document=doc)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        if d['decision'] == 'approve':
            old = doc.score
            GradeRevision.objects.create(
                document=doc,
                old_score=old,
                new_score=d['new_score'],
                reason=f'Banding disetujui: {d["response"]}'[:255],
                source=GradeRevision.Source.APPEAL,
                appeal=appeal,
                revised_by=request.user,
            )
            log_activity(request.user, 'Ubah nilai', f'{doc}: {old} -> {d["new_score"]} (banding)')
            doc.score = d['new_score']
            doc.save(update_fields=['score'])
            appeal.status = Appeal.Status.APPROVED
        else:
            appeal.status = Appeal.Status.REJECTED
        appeal.response = d['response']
        appeal.reviewed_by = request.user
        appeal.reviewed_at = timezone.now()
        appeal.save()
        log_activity(request.user, 'Putuskan banding', f'{appeal} oleh {request.user.username}')
        messages.success(request, 'Keputusan banding disimpan.')
        return redirect('appeal_list')
    return render(request, 'appeals/review_form.html', {'appeal': appeal, 'doc': doc, 'form': form})
