"""Pemeriksaan hak akses berbasis relasi kelas dan penugasan asdos-mahasiswa."""
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404

from accounts.models import User

from .models import ClassSection, Enrollment, TAAssignment


def ta_sections(user):
    return ClassSection.objects.filter(ta_assignments__asdos=user).select_related('course')


def student_sections(user):
    return ClassSection.objects.filter(enrollments__student=user).select_related('course')


def is_ta(user, section):
    return TAAssignment.objects.filter(asdos=user, section=section).exists()


def is_student_of(user, section):
    return Enrollment.objects.filter(student=user, section=section).exists()


def require_ta(user, section):
    if not is_ta(user, section):
        raise PermissionDenied('Anda bukan asisten dosen kelas ini.')


def section_for_ta(user, pk):
    section = get_object_or_404(ClassSection, pk=pk)
    require_ta(user, section)
    return section


def section_has_ta_scoping(section):
    return Enrollment.objects.filter(section=section, ta_assignment__isnull=False).exists()


def ta_students(user, section):
    """Mahasiswa yang menjadi bimbingan `user` pada `section`.
    Jika `section` memakai pemetaan Enrollment.ta_assignment, hanya kembalikan
    mahasiswa bimbingan `user`; jika belum, kembalikan semua mahasiswa terdaftar."""
    if not is_ta(user, section):
        return User.objects.none()
    qs = User.objects.filter(enrollments__section=section)
    if section_has_ta_scoping(section):
        qs = qs.filter(enrollments__ta_assignment__asdos=user)
    return qs.distinct().order_by('npm_nip', 'username')


def can_ta_manage_student(user, section, student):
    if not is_ta(user, section):
        return False
    if section_has_ta_scoping(section):
        return Enrollment.objects.filter(section=section, student=student, ta_assignment__asdos=user).exists()
    return Enrollment.objects.filter(section=section, student=student).exists()


def require_ta_for_student(user, section, student):
    require_ta(user, section)
    if not can_ta_manage_student(user, section, student):
        raise PermissionDenied('Mahasiswa ini bukan bagian dari kelompok bimbingan Anda.')


def filter_docs_for_ta(user, qs):
    """Saring QuerySet QuizDocument agar asdos hanya mengakses mahasiswa bimbingannya."""
    secs = list(ta_sections(user))
    if not secs:
        return qs.none()
    cond = Q()
    for sec in secs:
        sids = list(ta_students(user, sec).values_list('pk', flat=True))
        if sids:
            cond |= Q(quiz__section_id=sec.pk, student_id__in=sids)
    return qs.filter(cond) if cond else qs.none()


def filter_appeals_for_ta(user, qs):
    """Saring QuerySet Appeal agar asdos hanya mengakses banding mahasiswa bimbingannya."""
    secs = list(ta_sections(user))
    if not secs:
        return qs.none()
    cond = Q()
    for sec in secs:
        sids = list(ta_students(user, sec).values_list('pk', flat=True))
        if sids:
            cond |= Q(document__quiz__section_id=sec.pk, student_id__in=sids)
    return qs.filter(cond) if cond else qs.none()
