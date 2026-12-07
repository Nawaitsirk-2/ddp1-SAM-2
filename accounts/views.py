import os
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.access import filter_appeals_for_ta, filter_docs_for_ta, student_sections, ta_sections, ta_students
from appeals.models import Appeal
from quizzes.models import Quiz, QuizDocument, SeatingAssignment

from .forms import AdminUserCreateForm, TACodeForm
from .models import ActivityLog, User, log_activity
from .portal import SESSION_KEY, allow_asdos, allow_student, can_enter_asdos, can_enter_student, require_portal


def login_portal(request):
    """Halaman pemilihan portal masuk (Mahasiswa atau Asisten Dosen)."""
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'accounts/login_portal.html', {'next': request.GET.get('next', '')})


class PortalLoginView(LoginView):
    """Halaman masuk terpisah untuk Mahasiswa dan Asisten Dosen."""
    template_name = 'accounts/login.html'
    portal = 'student'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['portal'] = self.portal
        ctx['is_asdos_portal'] = self.portal == 'asdos'
        return ctx

    def form_valid(self, form):
        user = form.get_user()
        if self.portal == 'asdos' and not can_enter_asdos(user):
            form.add_error(None, _('Akun Anda tidak terdaftar sebagai Asisten Dosen. Silakan masuk melalui halaman Login Mahasiswa.'))
            return self.form_invalid(form)
        if self.portal == 'student' and not can_enter_student(user):
            form.add_error(None, _('Akun Anda tidak terdaftar sebagai Mahasiswa. Silakan masuk melalui halaman Login Asisten Dosen.'))
            return self.form_invalid(form)
        response = super().form_valid(form)
        self.request.session[SESSION_KEY] = self.portal
        return response


def _pct(score, max_score):
    if score is None or not max_score:
        return None
    return float(score) / float(max_score) * 100


@login_required
def dashboard(request):
    """Beranda: ringkasan & daftar kelas sesuai portal dan peran pengguna."""
    user = request.user
    t_secs = list(ta_sections(user).annotate(
        quiz_count=Count('quizzes', distinct=True),
    )) if allow_asdos(request) else []
    for sec in t_secs:
        sec.student_count = ta_students(user, sec).count()
    s_secs = list(student_sections(user).annotate(
        quiz_count=Count('quizzes', distinct=True),
    )) if allow_student(request) else []

    ta_ctx = None
    if t_secs:
        ta_quizzes = Quiz.objects.filter(section__in=t_secs).select_related('section__course')
        ungraded_docs = filter_docs_for_ta(
            user,
            QuizDocument.objects.filter(score__isnull=True).select_related('quiz__section__course', 'student'),
        )
        pending_appeals = filter_appeals_for_ta(
            user,
            Appeal.objects.filter(status=Appeal.Status.PENDING).select_related('document__quiz', 'student'),
        )
        ta_ctx = {
            'sections_count': len(t_secs),
            'quizzes_count': ta_quizzes.count(),
            'ungraded_count': ungraded_docs.count(),
            'pending_appeals_count': pending_appeals.count(),
            'recent_quizzes': ta_quizzes[:5],
            'ungraded_docs': ungraded_docs[:6],
            'pending_appeals': pending_appeals[:5],
        }

    student_ctx = None
    if s_secs:
        pub_docs = (QuizDocument.objects
                    .filter(student=user, quiz__section__in=s_secs, is_published=True)
                    .select_related('quiz__section__course')
                    .prefetch_related('appeals')
                    .order_by('-published_at', '-uploaded_at'))
        pub_list = list(pub_docs)
        pcts = [p for p in (_pct(d.score, d.quiz.max_score) for d in pub_list) if p is not None]
        my_appeals = Appeal.objects.filter(student=user).select_related('document__quiz')
        student_ctx = {
            'sections_count': len(s_secs),
            'published_count': len(pub_list),
            'pending_appeals_count': my_appeals.filter(status=Appeal.Status.PENDING).count(),
            'avg_pct': (sum(pcts) / len(pcts)) if pcts else None,
            'recent_docs': pub_list[:6],
            'recent_appeals': my_appeals[:5],
        }

    return render(request, 'accounts/dashboard.html', {
        'ta_sections': t_secs,
        'student_sections': s_secs,
        'ta_ctx': ta_ctx,
        'student_ctx': student_ctx,
    })


@login_required
def user_profile(request):
    """Profil pengguna:
    - Mahasiswa melihat nomor urut ujian (roll number) miliknya sendiri & penempatan ruang ujian.
    - Asisten Dosen melihat profil + daftar seluruh roll number mahasiswa bimbingannya."""
    user = request.user
    is_student_portal = allow_student(request)
    is_asdos_portal = allow_asdos(request)

    student_seatings = []
    if is_student_portal:
        student_seatings = list(
            SeatingAssignment.objects
            .filter(student=user)
            .select_related('quiz__section__course', 'room')
            .order_by('-created_at', 'quiz__title')
        )

    ta_student_groups = []
    ta_total_students = 0
    if is_asdos_portal:
        for sec in ta_sections(user).order_by('course__code', 'name'):
            sts = list(ta_students(user, sec))
            ta_total_students += len(sts)
            ta_student_groups.append({'section': sec, 'students': sts})

    return render(request, 'accounts/profile.html', {
        'is_student_portal': is_student_portal,
        'is_asdos_portal': is_asdos_portal,
        'student_seatings': student_seatings,
        'ta_student_groups': ta_student_groups,
        'ta_total_students': ta_total_students,
    })


@login_required
@require_portal('asdos')
def ta_code_settings(request):
    """Khusus Asisten Dosen: atur kode personal Asisten Dosen (mis. BIO) yang ditetapkan universitas."""
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if next_url and not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = ''
    form = TACodeForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        old_code = request.user.ta_code or '-'
        new_code = form.cleaned_data['ta_code']
        request.user.ta_code = new_code
        request.user.save(update_fields=['ta_code'])
        log_activity(request.user, 'Ubah kode asdos', f'{request.user.username}: {old_code} -> {new_code}')
        messages.success(request, _('Kode Asisten Dosen berhasil disimpan: %(code)s.') % {'code': new_code})
        return redirect(next_url or 'ta_code_settings')
    return render(request, 'accounts/ta_code_settings.html', {
        'form': form,
        'next_url': next_url,
    })


# ---------- Halaman Administrator ----------
@staff_member_required
def admin_users(request):
    q = (request.GET.get('q') or '').strip()
    role = (request.GET.get('role') or '').strip()
    qs = User.objects.all().order_by('username')
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q)
                       | Q(last_name__icontains=q) | Q(npm_nip__icontains=q)
                       | Q(ta_code__icontains=q) | Q(roll_number__icontains=q))
    if role in ('student', 'asdos'):
        qs = qs.filter(role=role)

    form = AdminUserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        u = form.save()
        log_activity(request.user, 'Buat pengguna', f'{u.username} ({u.get_role_display()})')
        messages.success(request, f'Pengguna {u.username} berhasil ditambahkan.')
        return redirect('admin_users')

    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'accounts/admin_users.html', {
        'page_obj': page, 'q': q, 'role': role, 'form': form,
    })


@staff_member_required
@require_POST
def admin_user_toggle(request, user_id):
    target = get_object_or_404(User, pk=user_id)
    if target.pk == request.user.pk:
        messages.error(request, 'Anda tidak dapat menonaktifkan akun Anda sendiri.')
        return redirect('admin_users')
    target.is_active = not target.is_active
    target.save(update_fields=['is_active'])
    state = 'diaktifkan' if target.is_active else 'dinonaktifkan'
    log_activity(request.user, 'Ubah status pengguna', f'{target.username} {state}')
    messages.success(request, f'Akun {target.username} {state}.')
    return redirect('admin_users')


@staff_member_required
def admin_activity(request):
    q = (request.GET.get('q') or '').strip()
    action = (request.GET.get('action') or '').strip()
    qs = ActivityLog.objects.select_related('user')
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(detail__icontains=q) | Q(action__icontains=q))
    if action:
        qs = qs.filter(action=action)
    actions = ActivityLog.objects.order_by('action').values_list('action', flat=True).distinct()
    page = Paginator(qs, 25).get_page(request.GET.get('page'))
    return render(request, 'accounts/admin_activity.html', {
        'page_obj': page, 'q': q, 'action': action, 'actions': actions,
    })


def create_backup_archive():
    """Buat arsip ZIP berisi database SQLite dan folder media; kembalikan Path."""
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    dest = backup_dir / f'kuis-digital-{stamp}.zip'
    db_path = Path(settings.DATABASES['default']['NAME'])
    media_root = Path(settings.MEDIA_ROOT)

    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        if db_path.exists():
            zf.write(db_path, arcname=db_path.name)
        if media_root.exists():
            for p in media_root.rglob('*'):
                if p.is_file():
                    zf.write(p, arcname=str(Path('media') / p.relative_to(media_root)))

    keep = max(1, getattr(settings, 'BACKUP_KEEP', 10))
    archives = sorted(backup_dir.glob('kuis-digital-*.zip'), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in archives[keep:]:
        old.unlink(missing_ok=True)
    return dest


@staff_member_required
def admin_settings(request):
    backup_dir = Path(settings.BACKUP_DIR)
    backups = []
    if backup_dir.exists():
        for p in sorted(backup_dir.glob('kuis-digital-*.zip'), key=lambda f: f.stat().st_mtime, reverse=True):
            st = p.stat()
            backups.append({
                'name': p.name,
                'size_kb': round(st.st_size / 1024, 1),
                'mtime': datetime.fromtimestamp(st.st_mtime),
            })
    return render(request, 'accounts/admin_settings.html', {
        'backups': backups,
        'max_upload_mb': settings.MAX_UPLOAD_MB,
        'max_batch_mb': getattr(settings, 'MAX_BATCH_UPLOAD_MB', 50),
        'backup_keep': getattr(settings, 'BACKUP_KEEP', 10),
        'debug': settings.DEBUG,
    })


@staff_member_required
@require_POST
def admin_create_backup(request):
    dest = create_backup_archive()
    log_activity(request.user, 'Buat cadangan', dest.name)
    messages.success(request, f'Cadangan {dest.name} berhasil dibuat.')
    return redirect('admin_settings')


@staff_member_required
def admin_download_backup(request, filename):
    safe_name = os.path.basename(filename)
    if safe_name != filename or not safe_name.endswith('.zip'):
        raise Http404
    path = Path(settings.BACKUP_DIR) / safe_name
    if not path.is_file():
        raise Http404
    return FileResponse(path.open('rb'), as_attachment=True, filename=safe_name)
