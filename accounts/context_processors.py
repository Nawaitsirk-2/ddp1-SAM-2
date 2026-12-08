"""Data navigasi (sidebar/topbar) untuk semua template."""
from django.utils.translation import gettext as _

from .portal import allow_asdos, allow_student


def navigation(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    is_ta = allow_asdos(request)
    is_student = allow_student(request)
    pending = 0
    tutorial_urls = None
    if is_ta:
        from academics.access import filter_appeals_for_ta
        from appeals.models import Appeal
        from quizzes.tutorial import build_tutorial_urls
        pending = filter_appeals_for_ta(user, Appeal.objects.filter(status=Appeal.Status.PENDING)).count()
        tutorial_urls = build_tutorial_urls(user)
    roles = [label for flag, label in ((is_ta, _('Asisten Dosen')), (is_student, _('Mahasiswa'))) if flag]
    if user.is_staff:
        roles.insert(0, _('Administrator'))
    match = getattr(request, 'resolver_match', None)
    return {
        'nav_is_ta': is_ta,
        'nav_is_student': is_student,
        'nav_pending_review': pending,
        'nav_role_label': ' · '.join(roles) or _('Pengguna'),
        'nav_active': match.url_name if match else '',
        'nav_initials': ''.join(w[0] for w in user.display_name.split()[:2]).upper() or '?',
        'tutorial_urls': tutorial_urls,
    }
