import os

from django import forms
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from .models import Quiz, RubricItem

ALLOWED_EXT = {'.pdf', '.jpg', '.jpeg', '.png'}


def validate_doc_file(f, max_mb=None):
    """Validasi ekstensi, ukuran, dan magic bytes file unggahan."""
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in ALLOWED_EXT:
        raise forms.ValidationError(_('Format tidak didukung. Gunakan PDF, JPG, atau PNG.'))
    limit_mb = max_mb or settings.MAX_UPLOAD_MB
    if f.size > limit_mb * 1024 * 1024:
        raise forms.ValidationError(_('Ukuran file maksimal %(mb)s MB.') % {'mb': limit_mb})
    head = f.read(8)
    f.seek(0)
    ok = (head.startswith(b'%PDF') if ext == '.pdf'
          else head.startswith(b'\xff\xd8') if ext in ('.jpg', '.jpeg')
          else head.startswith(b'\x89PNG'))
    if not ok:
        raise forms.ValidationError(_('Isi file tidak sesuai dengan ekstensinya.'))
    return f


class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ['title', 'max_score']
        labels = {'title': _('Judul kuis'), 'max_score': _('Nilai maksimum')}


class UploadForm(forms.Form):
    student = forms.ModelChoiceField(queryset=User.objects.none(), label=_('Mahasiswa'), empty_label=_('— Pilih mahasiswa —'))
    file = forms.FileField(label=_('Foto atau PDF lembar kuis'))

    def __init__(self, *args, section=None, ta_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if ta_user is not None:
            from academics.access import ta_students
            self.fields['student'].queryset = ta_students(ta_user, section)
        else:
            self.fields['student'].queryset = User.objects.filter(enrollments__section=section).order_by('username')
        self.fields['student'].label_from_instance = lambda u: f'{u.npm_nip or "-"} - {u.display_name}'

    def clean_file(self):
        return validate_doc_file(self.cleaned_data['file'])


class GradeForm(forms.Form):
    score = forms.DecimalField(label=_('Nilai'), min_value=0, max_digits=6, decimal_places=2)
    feedback = forms.CharField(label=_('Catatan untuk mahasiswa'), widget=forms.Textarea(attrs={'rows': 3}), required=False)
    reason = forms.CharField(label=_('Alasan revisi (wajib jika mengubah nilai sebelumnya)'), max_length=255, required=False)

    def __init__(self, *args, document, **kwargs):
        super().__init__(*args, **kwargs)
        self.document = document

    def clean(self):
        data = super().clean()
        score = data.get('score')
        if score is not None:
            if score > self.document.quiz.max_score:
                self.add_error('score', _('Nilai tidak boleh melebihi %(max)s.') % {'max': self.document.quiz.max_score})
            if self.document.score is not None and score != self.document.score and not data.get('reason'):
                self.add_error('reason', _('Isi alasan karena nilai ini mengubah nilai sebelumnya.'))
        return data


class RubricItemForm(forms.ModelForm):
    class Meta:
        model = RubricItem
        fields = ['title', 'description', 'max_points']
        labels = {
            'title': _('Nama komponen'),
            'description': _('Kriteria penilaian (opsional)'),
            'max_points': _('Poin maksimum'),
        }

    def clean_max_points(self):
        val = self.cleaned_data['max_points']
        if val <= 0:
            raise forms.ValidationError(_('Poin maksimum harus lebih dari 0.'))
        return val


class AnswerSheetForm(forms.Form):
    pages_per_student = forms.IntegerField(
        label=_('Jumlah halaman per mahasiswa'), min_value=1, max_value=6, initial=1,
        help_text=_('Setiap halaman memuat kode QR unik agar hasil pindai dapat dipisahkan otomatis.')
    )


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data]
        return [single(data, initial)]


class BatchScanForm(forms.Form):
    files = MultipleFileField(label=_('Pilih satu atau beberapa file PDF/foto hasil pindai (ADF)'))
    replace_existing = forms.BooleanField(
        label=_('Timpa dokumen mahasiswa yang sudah pernah diunggah'),
        required=False, initial=False,
    )

    def clean_files(self):
        files = self.cleaned_data['files']
        if not files:
            raise forms.ValidationError(_('Pilih minimal satu file PDF atau gambar.'))
        max_files = getattr(settings, 'MAX_BATCH_FILES', 30)
        if len(files) > max_files:
            raise forms.ValidationError(_('Maksimal %(n)s file dalam satu kali unggah.') % {'n': max_files})
        max_mb = getattr(settings, 'MAX_BATCH_UPLOAD_MB', 50)
        for f in files:
            validate_doc_file(f, max_mb=max_mb)
        return files
