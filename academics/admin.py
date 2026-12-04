from django.contrib import admin

from .models import ClassSection, Course, Enrollment, TAAssignment

admin.site.register(Course)
admin.site.register(ClassSection)
admin.site.register(Enrollment)
admin.site.register(TAAssignment)
