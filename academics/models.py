from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Course(models.Model):
    code = models.CharField('kode', max_length=20, unique=True)
    name = models.CharField('nama mata kuliah', max_length=120)

    class Meta:
        verbose_name = 'mata kuliah'
        verbose_name_plural = 'mata kuliah'

    def __str__(self):
        return f'{self.code} - {self.name}'


class ClassSection(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='sections')
    name = models.CharField('kelas', max_length=20)          # contoh: A
    term = models.CharField('semester', max_length=30)        # contoh: Gasal 2026/2027

    class Meta:
        unique_together = ('course', 'name', 'term')
        verbose_name = 'kelas'
        verbose_name_plural = 'kelas'

    def __str__(self):
        return f'{self.course.name} - Kelas {self.name} ({self.term})'


class TAAssignment(models.Model):
    asdos = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ta_assignments')
    section = models.ForeignKey(ClassSection, on_delete=models.CASCADE, related_name='ta_assignments')

    class Meta:
        unique_together = ('asdos', 'section')
        verbose_name = 'penugasan asdos'
        verbose_name_plural = 'penugasan asdos'

    def clean(self):
        if self.asdos_id and getattr(self.asdos, 'role', None) == 'student':
            raise ValidationError('Mahasiswa tidak dapat ditugaskan sebagai asisten dosen.')

    def __str__(self):
        return f'{self.asdos} mengampu {self.section}'


class Enrollment(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrollments')
    section = models.ForeignKey(ClassSection, on_delete=models.CASCADE, related_name='enrollments')
    ta_assignment = models.ForeignKey(
        TAAssignment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student_enrollments',
        verbose_name='asdos pembimbing',
    )

    class Meta:
        unique_together = ('student', 'section')
        verbose_name = 'keanggotaan mahasiswa'
        verbose_name_plural = 'keanggotaan mahasiswa'

    def clean(self):
        if self.student_id and getattr(self.student, 'role', None) == 'asdos':
            raise ValidationError('Asisten dosen tidak dapat didaftarkan sebagai mahasiswa.')
        if self.ta_assignment_id and self.section_id and self.ta_assignment.section_id != self.section_id:
            raise ValidationError('Penugasan asdos harus berasal dari kelas yang sama.')

    def __str__(self):
        return f'{self.student} di {self.section}'
