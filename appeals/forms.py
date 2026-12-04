from django import forms
from django.utils.translation import gettext_lazy as _


class AppealForm(forms.Form):
    reason = forms.CharField(
        label=_('Alasan banding'),
        widget=forms.Textarea(attrs={'rows': 4}),
        min_length=10,
        help_text=_('Jelaskan bagian penilaian yang menurut Anda kurang tepat.'),
    )


class ReviewForm(forms.Form):
    DECISIONS = [('approve', _('Setujui (revisi nilai)')), ('reject', _('Tolak'))]
    decision = forms.ChoiceField(label=_('Keputusan'), choices=DECISIONS, widget=forms.RadioSelect)
    new_score = forms.DecimalField(label=_('Nilai baru (jika disetujui)'), required=False, min_value=0, max_digits=6, decimal_places=2)
    response = forms.CharField(label=_('Tanggapan untuk mahasiswa'), widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, document, **kwargs):
        super().__init__(*args, **kwargs)
        self.document = document

    def clean(self):
        data = super().clean()
        if data.get('decision') == 'approve':
            ns = data.get('new_score')
            if ns is None:
                self.add_error('new_score', _('Isi nilai baru jika banding disetujui.'))
            elif ns > self.document.quiz.max_score:
                self.add_error('new_score', _('Nilai tidak boleh melebihi %(max)s.') % {'max': self.document.quiz.max_score})
        return data
