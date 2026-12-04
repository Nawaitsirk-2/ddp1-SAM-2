from django.contrib import admin

from .models import Annotation, GradeRevision, Quiz, QuizDocument, RubricItem, RubricScore

admin.site.register(Quiz)
admin.site.register(QuizDocument)
admin.site.register(GradeRevision)
admin.site.register(Annotation)
admin.site.register(RubricItem)
admin.site.register(RubricScore)
