from django import forms
from django.utils.translation import gettext_lazy as _

from .models import User


class AdminUserCreateForm(forms.ModelForm):
    password = forms.CharField(label=_('Kata sandi awal'), widget=forms.PasswordInput, min_length=6)

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'npm_nip', 'role', 'is_staff']
        labels = {
            'username': _('Username'),
            'first_name': _('Nama depan'),
            'last_name': _('Nama belakang'),
            'email': _('Email'),
            'npm_nip': _('NPM / NIP'),
            'role': _('Peran utama'),
            'is_staff': _('Akses administrator'),
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user
