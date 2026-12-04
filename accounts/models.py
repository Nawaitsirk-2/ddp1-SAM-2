from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """User kustom. Hak akses sebenarnya ditentukan oleh relasi per kelas
    (Enrollment / TAAssignment), sehingga satu orang bisa menjadi mahasiswa
    di satu kelas dan asdos di kelas lain."""

    class Role(models.TextChoices):
        STUDENT = 'student', 'Mahasiswa'
        ASDOS = 'asdos', 'Asisten Dosen'

    role = models.CharField('peran', max_length=10, choices=Role.choices, default=Role.STUDENT)
    # NPM (mahasiswa) atau NIP/ID asdos; dipakai untuk pencarian dan pemetaan SSO nanti.
    npm_nip = models.CharField('NPM/ID', max_length=30, unique=True, null=True, blank=True)

    @property
    def display_name(self):
        return self.get_full_name() or self.username


class ActivityLog(models.Model):
    """Riwayat aktivitas penting (login, upload, nilai, banding, dll)."""
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='activities')
    action = models.CharField('aksi', max_length=60)
    detail = models.TextField('keterangan', blank=True)
    created_at = models.DateTimeField('waktu', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'riwayat aktivitas'
        verbose_name_plural = 'riwayat aktivitas'

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M} {self.user} {self.action}'


def log_activity(user, action, detail=''):
    ActivityLog.objects.create(user=user, action=action, detail=detail)
