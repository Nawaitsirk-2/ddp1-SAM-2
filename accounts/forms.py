import re

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import User

_TA_CODE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9\-]{0,19}$')


def _clean_ta_code_value(raw, exclude_pk=None, required=False):
    val = (raw or '').strip().upper()
    if not val:
        if required:
            raise forms.ValidationError(_('Masukkan kode Asisten Dosen Anda (mis. BIO).'))
        return None
    if not _TA_CODE_RE.match(val):
        raise forms.ValidationError(_('Kode asdos hanya boleh berisi huruf, angka, dan tanda hubung (maks. 20 karakter).'))
    qs = User.objects.filter(ta_code__iexact=val)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    if qs.exists():
        raise forms.ValidationError(_('Kode asdos ini sudah digunakan oleh asisten dosen lain.'))
    return val


class AdminUserCreateForm(forms.ModelForm):
    password = forms.CharField(label=_('Kata sandi awal'), widget=forms.PasswordInput, min_length=6)

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'npm_nip', 'roll_number', 'ta_code', 'role', 'is_staff']
        labels = {
            'username': _('Username'),
            'first_name': _('Nama depan'),
            'last_name': _('Nama belakang'),
            'email': _('Email'),
            'npm_nip': _('NPM / NIP'),
            'roll_number': _('Nomor Urut / Roll Number (mahasiswa, mis. R001)'),
            'ta_code': _('Kode Asdos (opsional, mis. BIO)'),
            'role': _('Peran utama'),
            'is_staff': _('Akses administrator'),
        }

    def clean_roll_number(self):
        val = (self.cleaned_data.get('roll_number') or '').strip().upper()
        if not val:
            return None
        if User.objects.filter(roll_number__iexact=val).exists():
            raise forms.ValidationError(_('Nomor urut ujian ini sudah digunakan oleh mahasiswa lain.'))
        return val

    def clean_ta_code(self):
        return _clean_ta_code_value(self.cleaned_data.get('ta_code'), required=False)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user


class TACodeForm(forms.Form):
    ta_code = forms.CharField(
        label=_('Kode Asisten Dosen (Kode Asdos)'),
        max_length=20,
        help_text=_('Masukkan kode personal Asisten Dosen dari universitas (mis. BIO, APP). Kode ini digunakan pada format nama file NamaMahasiswa_NPM_KodeAsdos.pdf.'),
        widget=forms.TextInput(attrs={'placeholder': 'BIO', 'autocomplete': 'off', 'style': 'text-transform:uppercase;'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and not self.is_bound:
            self.fields['ta_code'].initial = user.ta_code or ''

    def clean_ta_code(self):
        return _clean_ta_code_value(
            self.cleaned_data.get('ta_code'),
            exclude_pk=self.user.pk if self.user else None,
            required=True,
        )
