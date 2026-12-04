from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('i18n/', include('django.conf.urls.i18n')),
    path('kuis/', include('quizzes.urls')),
    path('banding/', include('appeals.urls')),
    path('', include('accounts.urls')),
]
