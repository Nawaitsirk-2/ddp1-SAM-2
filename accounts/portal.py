"""Pemisahan portal masuk dan hak akses antara Mahasiswa dan Asisten Dosen."""
from functools import wraps

from django.core.exceptions import PermissionDenied

from academics.models import Enrollment, TAAssignment

SESSION_KEY = 'portal_mode'


def get_portal_mode(request):
    mode = request.session.get(SESSION_KEY)
    return mode if mode in ('student', 'asdos') else None


def can_enter_student(user):
    if not user or not user.is_authenticated:
        return False
    return user.role == 'student' or Enrollment.objects.filter(student=user).exists() or user.is_staff


def can_enter_asdos(user):
    if not user or not user.is_authenticated:
        return False
    return user.role == 'asdos' or TAAssignment.objects.filter(asdos=user).exists() or user.is_staff


def allow_student(request):
    mode = get_portal_mode(request)
    if mode == 'asdos':
        return False
    return can_enter_student(request.user)


def allow_asdos(request):
    mode = get_portal_mode(request)
    if mode == 'student':
        return False
    return can_enter_asdos(request.user)


def require_portal(portal):
    """Batasi view hanya untuk portal 'student' atau 'asdos'."""
    def decorator(view_fn):
        @wraps(view_fn)
        def wrapper(request, *args, **kwargs):
            ok = allow_student(request) if portal == 'student' else allow_asdos(request)
            if not ok:
                raise PermissionDenied('Fitur ini tidak tersedia pada peran masuk Anda saat ini.')
            return view_fn(request, *args, **kwargs)
        return wrapper
    return decorator
