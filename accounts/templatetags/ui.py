"""Komponen UI kecil yang dipakai ulang di semua template (lencana status, format nilai)."""
from decimal import Decimal

from django import template
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

register = template.Library()

DOC_STATUS = {
    None: (_('Belum diunggah'), 'muted', 'bi-cloud-slash'),
    'ungraded': (_('Belum dinilai'), 'warning', 'bi-hourglass-split'),
    'graded': (_('Sudah dinilai'), 'info', 'bi-check2-circle'),
    'published': (_('Dipublikasikan'), 'success', 'bi-broadcast'),
}
APPEAL_STATUS = {
    'pending': (_('Menunggu'), 'warning', 'bi-hourglass-split'),
    'approved': (_('Disetujui'), 'success', 'bi-check-circle'),
    'rejected': (_('Ditolak'), 'danger', 'bi-x-circle'),
}
REVISION_SOURCE = {
    'initial': (_('Input nilai awal'), 'muted'),
    'ta': (_('Koreksi oleh asdos'), 'info'),
    'appeal': (_('Revisi melalui banding'), 'accent'),
}


def _badge(label, tone, icon=None):
    if icon:
        return format_html('<span class="badge-status badge-{}"><i class="bi {}"></i>{}</span>', tone, icon, label)
    return format_html('<span class="badge-status badge-{}">{}</span>', tone, label)


@register.filter
def doc_badge(doc):
    """Lencana status dokumen kuis; terima QuizDocument atau None (belum diunggah)."""
    return _badge(*DOC_STATUS[getattr(doc, 'status_key', None) if doc else None])


@register.filter
def appeal_badge(appeal):
    status = getattr(appeal, 'status', appeal)
    return _badge(*APPEAL_STATUS.get(status, (status, 'muted', None)))


@register.filter
def revision_badge(revision):
    return _badge(*REVISION_SOURCE.get(revision.source, (revision.source, 'muted')))


@register.filter
def score(value):
    """Format nilai: 80.00 -> 80, 82.50 -> 82,5. Kosong -> '–'."""
    if value is None or value == '':
        return '–'
    d = Decimal(value).quantize(Decimal('0.01')).normalize()
    text = format(d, 'f')
    return text.replace('.', ',')


@register.filter
def pct_tone(pct):
    """Warna nilai berdasarkan persentase."""
    if pct is None:
        return 'muted'
    pct = float(pct)
    return 'success' if pct >= 80 else 'info' if pct >= 60 else 'warning' if pct >= 40 else 'danger'


@register.simple_tag(takes_context=True)
def active(context, *names):
    return 'active' if context.get('nav_active') in names else ''
