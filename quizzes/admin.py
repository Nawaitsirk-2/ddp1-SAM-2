from django.contrib import admin

from .models import (
    Annotation, ExamRoom, GradeRevision, Quiz, QuizDocument,
    RubricItem, RubricScore, SeatingAssignment,
)

admin.site.register(Quiz)
admin.site.register(QuizDocument)
admin.site.register(GradeRevision)
admin.site.register(Annotation)
admin.site.register(RubricItem)
admin.site.register(RubricScore)
admin.site.register(ExamRoom)
admin.site.register(SeatingAssignment)
