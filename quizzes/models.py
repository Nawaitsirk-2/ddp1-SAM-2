import os

from django.conf import settings
from django.db import models
from django.utils import timezone

from academics.models import ClassSection
from .naming import formatted_paper_filename, get_ta_code, sorted_document_relpath


def document_path(instance, filename):
    """Simpan lembar kuis ke folder tugas per mahasiswa dengan format:
    StudentName_NPM_CodeOfTeachingAssistant.<ext>."""
    return sorted_document_relpath(
        instance.quiz,
        instance.student,
        uploader=instance.uploaded_by,
        filename=filename,
    )


class Quiz(models.Model):
    section = models.ForeignKey(ClassSection, on_delete=models.CASCADE, related_name='quizzes')
    title = models.CharField('judul kuis', max_length=120)
    max_score = models.DecimalField('nilai maksimum', max_digits=6, decimal_places=2, default=100)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'kuis'
        verbose_name_plural = 'kuis'

    def __str__(self):
        return f'{self.title} ({self.section})'


class QuizDocument(models.Model):
    """Lembar kuis satu mahasiswa. File asli tidak pernah ditimpa oleh koreksi."""
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='documents')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quiz_documents')
    original_file = models.FileField('file lembar kuis', upload_to=document_path, max_length=255)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    score = models.DecimalField('nilai', max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField('catatan asdos', blank=True)
    is_published = models.BooleanField('dipublikasikan', default=False)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('quiz', 'student')
        ordering = ['student__username']
        verbose_name = 'dokumen kuis'
        verbose_name_plural = 'dokumen kuis'

    def __str__(self):
        return f'{self.quiz.title} - {self.student}'

    @property
    def status_label(self):
        if self.is_published:
            return 'Dipublikasikan'
        return 'Sudah dinilai' if self.score is not None else 'Belum dinilai'

    @property
    def status_key(self):
        """Kunci status untuk lencana UI: published / graded / ungraded."""
        if self.is_published:
            return 'published'
        return 'graded' if self.score is not None else 'ungraded'

    @property
    def score_pct(self):
        if self.score is None or not self.quiz.max_score:
            return None
        return float(self.score) / float(self.quiz.max_score) * 100

    @property
    def is_image(self):
        return self.original_file.name.lower().endswith(('.jpg', '.jpeg', '.png'))

    @property
    def formatted_filename(self):
        if self.original_file and self.original_file.name:
            return os.path.basename(self.original_file.name)
        return formatted_paper_filename(self.quiz, self.student, uploader=self.uploaded_by)

    @property
    def folder_path(self):
        if self.original_file and self.original_file.name:
            return os.path.dirname(self.original_file.name).replace('\\', '/')
        return ''

    @property
    def ta_code(self):
        return get_ta_code(self.quiz.section, self.student, uploader=self.uploaded_by, fallback_user=self.quiz.created_by)

    def publish(self):
        self.is_published = True
        self.published_at = timezone.now()
        self.save(update_fields=['is_published', 'published_at'])


class GradeRevision(models.Model):
    """Riwayat perubahan nilai agar revisi bisa ditelusuri. Catatan tidak pernah dihapus."""

    class Source(models.TextChoices):
        INITIAL = 'initial', 'Input nilai awal'
        TA = 'ta', 'Koreksi oleh asdos'
        APPEAL = 'appeal', 'Revisi melalui banding'

    document = models.ForeignKey(QuizDocument, on_delete=models.CASCADE, related_name='revisions')
    old_score = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    new_score = models.DecimalField(max_digits=6, decimal_places=2)
    reason = models.CharField('alasan', max_length=255)
    source = models.CharField('jenis revisi', max_length=10, choices=Source.choices, default=Source.TA)
    appeal = models.ForeignKey('appeals.Appeal', null=True, blank=True, on_delete=models.SET_NULL,
                               related_name='revisions', verbose_name='banding terkait')
    revised_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'revisi nilai'
        verbose_name_plural = 'revisi nilai'

    def __str__(self):
        return f'{self.document}: {self.old_score} -> {self.new_score} ({self.get_source_display()})'


class RubricItem(models.Model):
    """Komponen rubrik penilaian satu kuis (mis. 'Soal 1', bobot 20 poin)."""
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='rubric_items')
    title = models.CharField('komponen', max_length=120)
    description = models.CharField('kriteria', max_length=255, blank=True)
    max_points = models.DecimalField('poin maksimum', max_digits=6, decimal_places=2)
    order = models.PositiveIntegerField('urutan', default=0)

    class Meta:
        ordering = ['order', 'pk']
        verbose_name = 'komponen rubrik'
        verbose_name_plural = 'komponen rubrik'

    def __str__(self):
        return f'{self.quiz.title} - {self.title} ({self.max_points})'


class RubricScore(models.Model):
    """Poin yang diperoleh mahasiswa untuk satu komponen rubrik."""
    document = models.ForeignKey(QuizDocument, on_delete=models.CASCADE, related_name='rubric_scores')
    item = models.ForeignKey(RubricItem, on_delete=models.CASCADE, related_name='scores')
    points = models.DecimalField('poin', max_digits=6, decimal_places=2)

    class Meta:
        unique_together = ('document', 'item')
        verbose_name = 'nilai rubrik'
        verbose_name_plural = 'nilai rubrik'


class Annotation(models.Model):
    """Koreksi digital per halaman. Disimpan terpisah dari file asli,
    sehingga dokumen asli tidak pernah tertimpa."""
    document = models.ForeignKey(QuizDocument, on_delete=models.CASCADE, related_name='annotations')
    page = models.PositiveIntegerField('halaman', default=0)          # mulai dari 0
    data = models.JSONField('objek anotasi', default=list)           # koordinat dinormalisasi 0..1
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('document', 'page')
        verbose_name = 'anotasi'
        verbose_name_plural = 'anotasi'


class ExamRoom(models.Model):
    """Ruang ujian untuk generator denah tempat duduk."""
    code = models.CharField('kode ruang', max_length=20, unique=True)
    name = models.CharField('nama ruang', max_length=80)
    rows = models.PositiveSmallIntegerField('jumlah baris', default=6)
    cols = models.PositiveSmallIntegerField('jumlah kolom', default=5)

    class Meta:
        ordering = ['code']
        verbose_name = 'ruang ujian'
        verbose_name_plural = 'ruang ujian'

    @property
    def capacity(self):
        return self.rows * self.cols

    def __str__(self):
        return f'{self.name} (Kapasitas {self.capacity})'


class SeatingAssignment(models.Model):
    """Penempatan kursi mahasiswa per kuis & ruang ujian.
    Kursi pada denah hanya menampilkan nomor urut (roll number) mahasiswa."""
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='seating_assignments')
    room = models.ForeignKey(ExamRoom, on_delete=models.CASCADE, related_name='seating_assignments')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='seating_assignments')
    seat_number = models.PositiveSmallIntegerField('nomor kursi')
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (('quiz', 'student'), ('quiz', 'room', 'seat_number'))
        ordering = ['room__code', 'seat_number']
        verbose_name = 'penempatan kursi'
        verbose_name_plural = 'penempatan kursi'

    def __str__(self):
        rn = self.student.roll_number or self.student.username
        return f'{self.quiz.title} · {self.room.code} #{self.seat_number} ({rn})'
