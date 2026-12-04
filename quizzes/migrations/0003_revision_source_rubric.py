import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def classify_revisions(apps, schema_editor):
    """Isi jenis revisi untuk catatan lama berdasarkan pola yang dipakai kode sebelumnya."""
    GradeRevision = apps.get_model('quizzes', 'GradeRevision')
    for r in GradeRevision.objects.all():
        if r.old_score is None:
            r.source = 'initial'
        elif (r.reason or '').startswith('Banding disetujui'):
            r.source = 'appeal'
        else:
            r.source = 'ta'
        r.save(update_fields=['source'])


class Migration(migrations.Migration):

    dependencies = [
        ('quizzes', '0002_annotation'),
        ('appeals', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='graderevision',
            options={'ordering': ['-created_at', '-pk'], 'verbose_name': 'revisi nilai',
                     'verbose_name_plural': 'revisi nilai'},
        ),
        migrations.AddField(
            model_name='graderevision',
            name='source',
            field=models.CharField(choices=[('initial', 'Input nilai awal'), ('ta', 'Koreksi oleh asdos'),
                                            ('appeal', 'Revisi melalui banding')],
                                   default='ta', max_length=10, verbose_name='jenis revisi'),
        ),
        migrations.AddField(
            model_name='graderevision',
            name='appeal',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name='revisions', to='appeals.appeal', verbose_name='banding terkait'),
        ),
        migrations.RunPython(classify_revisions, migrations.RunPython.noop),
        migrations.CreateModel(
            name='RubricItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=120, verbose_name='komponen')),
                ('description', models.CharField(blank=True, max_length=255, verbose_name='kriteria')),
                ('max_points', models.DecimalField(decimal_places=2, max_digits=6, verbose_name='poin maksimum')),
                ('order', models.PositiveIntegerField(default=0, verbose_name='urutan')),
                ('quiz', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rubric_items',
                                           to='quizzes.quiz')),
            ],
            options={'ordering': ['order', 'pk'], 'verbose_name': 'komponen rubrik',
                     'verbose_name_plural': 'komponen rubrik'},
        ),
        migrations.CreateModel(
            name='RubricScore',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('points', models.DecimalField(decimal_places=2, max_digits=6, verbose_name='poin')),
                ('document', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                               related_name='rubric_scores', to='quizzes.quizdocument')),
                ('item', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='scores',
                                           to='quizzes.rubricitem')),
            ],
            options={'verbose_name': 'nilai rubrik', 'verbose_name_plural': 'nilai rubrik',
                     'unique_together': {('document', 'item')}},
        ),
    ]
