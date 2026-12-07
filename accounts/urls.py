from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profil/', views.user_profile, name='user_profile'),
    path('masuk/', views.login_portal, name='login'),
    path('masuk/mahasiswa/', views.PortalLoginView.as_view(portal='student'), name='login_student'),
    path('masuk/asdos/', views.PortalLoginView.as_view(portal='asdos'), name='login_asdos'),
    path('keluar/', auth_views.LogoutView.as_view(), name='logout'),
    path('asdos/kode-asdos/', views.ta_code_settings, name='ta_code_settings'),
    path('pengelola/pengguna/', views.admin_users, name='admin_users'),
    path('pengelola/pengguna/<int:user_id>/status/', views.admin_user_toggle, name='admin_user_toggle'),
    path('pengelola/aktivitas/', views.admin_activity, name='admin_activity'),
    path('pengelola/pengaturan/', views.admin_settings, name='admin_settings'),
    path('pengelola/pengaturan/cadangan/', views.admin_create_backup, name='admin_create_backup'),
    path('pengelola/pengaturan/cadangan/<str:filename>/', views.admin_download_backup, name='admin_download_backup'),
]
