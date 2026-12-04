"""View ruang koreksi digital: tampilan halaman, simpan/baca anotasi, unduh hasil koreksi."""
import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods
import io

from accounts.models import log_activity
from accounts.portal import allow_asdos, allow_student, require_portal
from academics.access import can_ta_manage_student, require_ta_for_student

from . import pdf
from .models import Annotation, QuizDocument


def _doc_for_view(request, doc_id):
    """Asdos kelas boleh selalu; mahasiswa hanya pemilik & sudah dipublikasikan."""
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section', 'student'), pk=doc_id)
    allowed = (allow_asdos(request) and can_ta_manage_student(request.user, doc.quiz.section, doc.student)) or (
        allow_student(request) and doc.student_id == request.user.pk and doc.is_published)
    if not allowed:
        raise PermissionDenied
    return doc


def _workspace(request, doc, editable):
    return render(request, 'quizzes/workspace.html', {
        'doc': doc, 'editable': editable, 'page_total': pdf.page_count(doc)})


@login_required
@require_portal('asdos')
def workspace_edit(request, doc_id):
    doc = get_object_or_404(QuizDocument.objects.select_related('quiz__section', 'student'), pk=doc_id)
    require_ta_for_student(request.user, doc.quiz.section, doc.student)
    return _workspace(request, doc, editable=True)


@login_required
def workspace_view(request, doc_id):
    doc = _doc_for_view(request, doc_id)
    return _workspace(request, doc, editable=False)


@login_required
def page_image(request, doc_id, page):
    doc = _doc_for_view(request, doc_id)
    try:
        png = pdf.render_page_png(doc, page)
    except IndexError:
        raise Http404
    return HttpResponse(png, content_type='image/png')


@login_required
@require_http_methods(['GET', 'POST'])
def annotations(request, doc_id):
    doc = _doc_for_view(request, doc_id)
    if request.method == 'GET':
        return JsonResponse({'pages': {str(a.page): a.data for a in doc.annotations.all()}})

    if not allow_asdos(request):
        raise PermissionDenied
    require_ta_for_student(request.user, doc.quiz.section, doc.student)  # hanya asdos pembimbing yang boleh menyimpan
    try:
        payload = json.loads(request.body)
        pages = payload['pages']
        total = pdf.page_count(doc)
        cleaned = {}
        for key, objs in pages.items():
            idx = int(key)
            if not 0 <= idx < total:
                raise ValueError('Nomor halaman tidak valid.')
            cleaned[idx] = pdf.clean_objects(objs)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        return JsonResponse({'ok': False, 'error': str(e) or 'Data tidak valid.'}, status=400)
    for idx, objs in cleaned.items():
        Annotation.objects.update_or_create(document=doc, page=idx,
                                            defaults={'data': objs, 'updated_by': request.user})
    log_activity(request.user, 'Simpan anotasi', f'{doc} ({len(cleaned)} halaman)')
    return JsonResponse({'ok': True})


@login_required
def download_corrected(request, doc_id):
    doc = _doc_for_view(request, doc_id)
    by_page = {a.page: a.data for a in doc.annotations.all()}
    data = pdf.flatten(doc, by_page)
    return FileResponse(io.BytesIO(data), content_type='application/pdf', as_attachment=True,
                        filename=f'hasil-koreksi-{doc.quiz_id}-{doc.student.username}.pdf')
