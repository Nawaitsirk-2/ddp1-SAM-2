"""Statistik nilai, kalkulator, dan ekspor."""
import csv
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render

from accounts.models import User, log_activity
from accounts.portal import require_portal
from academics.access import require_ta, ta_sections, ta_students

from .models import Quiz

BINS = [(0, 20), (20, 40), (40, 60), (60, 80), (80, 100.0001)]


def summarize(scores, max_score):
    """Rata-rata, tertinggi, terendah, dan sebaran (dalam persen dari nilai maksimum)."""
    if not scores:
        return None
    pct = [float(s) / float(max_score) * 100 for s in scores]
    dist = [{'label': f'{lo}–{min(int(hi), 100)}%', 'count': sum(lo <= p < hi for p in pct),
             'is_low': hi <= 40} for lo, hi in BINS]
    top = max(d['count'] for d in dist) or 1
    for d in dist:
        d['width'] = round(d['count'] / top * 100)
    return {'n': len(scores), 'avg': sum(scores) / Decimal(len(scores)),
            'max': max(scores), 'min': min(scores), 'dist': dist}


@login_required
@require_portal('asdos')
def ta_stats_overview(request):
    sections = ta_sections(request.user)
    quizzes = Quiz.objects.filter(section__in=sections).select_related('section__course')
    rows = []
    for q in quizzes:
        students_qs = ta_students(request.user, q.section)
        scores = list(q.documents.filter(student__in=students_qs, score__isnull=False).values_list('score', flat=True))
        total = students_qs.count()
        rows.append({'quiz': q, 's': summarize(scores, q.max_score), 'total': total})
    return render(request, 'quizzes/ta_stats_overview.html', {'rows': rows})


@login_required
@require_portal('asdos')
def quiz_stats(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('section__course'), pk=quiz_id)
    require_ta(request.user, quiz.section)
    students_qs = ta_students(request.user, quiz.section)
    scores = list(quiz.documents.filter(student__in=students_qs, score__isnull=False).values_list('score', flat=True))
    total = students_qs.count()
    return render(request, 'quizzes/stats.html', {'quiz': quiz, 's': summarize(scores, quiz.max_score), 'total': total})


def _safe(cell):
    """Cegah CSV/formula injection saat file dibuka di Excel."""
    cell = '' if cell is None else str(cell)
    return "'" + cell if cell[:1] in ('=', '+', '-', '@', '\t', '\r') else cell


@login_required
@require_portal('asdos')
def export_csv(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    require_ta(request.user, quiz.section)
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="nilai-kuis-{quiz.pk}.csv"'
    resp.write('\ufeff')   # agar Excel membaca UTF-8
    w = csv.writer(resp)
    w.writerow(['NPM', 'Nama', 'Nilai', 'Nilai Maksimum', 'Status', 'Catatan'])
    docs = {d.student_id: d for d in quiz.documents.all()}
    for s in ta_students(request.user, quiz.section):
        d = docs.get(s.pk)
        w.writerow([_safe(s.npm_nip), _safe(s.display_name), '' if not d or d.score is None else d.score,
                    quiz.max_score, d.status_label if d else 'Belum ada dokumen', _safe(d.feedback if d else '')])
    log_activity(request.user, 'Ekspor nilai', quiz.title)
    return resp
