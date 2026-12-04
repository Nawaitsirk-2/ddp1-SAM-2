from django.conf import settings
from django.db import models

from quizzes.models import QuizDocument


class Appeal(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Menunggu'
        APPROVED = 'approved', 'Disetujui'
        REJECTED = 'rejected', 'Ditolak'

    document = models.ForeignKey(QuizDocument, on_delete=models.CASCADE, related_name='appeals')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='appeals')
    reason = models.TextField('alasan banding')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    response = models.TextField('tanggapan asdos', blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'banding'
        verbose_name_plural = 'banding'

    def __str__(self):
        return f'Banding {self.document} ({self.get_status_display()})'
