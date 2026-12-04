from django.urls import path

from . import annotation, stats, views

urlpatterns = [
    path('kelas-saya/', views.my_classes, name='my_classes'),
    path('arsip-saya/', views.student_archive, name='student_archive'),
    path('statistik-saya/', views.student_stats, name='student_stats'),
    path('kalkulator/', views.grade_calculator, name='grade_calculator'),
    path('asdos/kelas/', views.ta_classes, name='ta_classes'),
    path('asdos/kelola/', views.ta_quizzes, name='ta_quizzes'),
    path('asdos/arsip/', views.ta_archive, name='ta_archive'),
    path('asdos/statistik/', stats.ta_stats_overview, name='ta_stats_overview'),

    path('kelas/<int:section_id>/', views.section_detail, name='section_detail'),
    path('kelas/<int:section_id>/buat/', views.quiz_create, name='quiz_create'),
    path('<int:quiz_id>/', views.quiz_detail, name='quiz_detail'),
    path('<int:quiz_id>/rubrik/', views.quiz_rubric, name='quiz_rubric'),
    path('rubrik/<int:item_id>/hapus/', views.rubric_delete, name='rubric_delete'),
    path('<int:quiz_id>/lembar-qr/', views.quiz_answer_sheets, name='quiz_answer_sheets'),
    path('<int:quiz_id>/impor-scan/', views.quiz_scan_import, name='quiz_scan_import'),
    path('<int:quiz_id>/publikasi-semua/', views.publish_all, name='publish_all'),
    path('dokumen/<int:doc_id>/nilai/', views.grade_document, name='grade_document'),
    path('dokumen/<int:doc_id>/publikasi/', views.publish_document, name='publish_document'),
    path('dokumen/<int:doc_id>/file/', views.document_file, name='document_file'),
    path('dokumen/<int:doc_id>/koreksi/', annotation.workspace_edit, name='workspace_edit'),
    path('dokumen/<int:doc_id>/hasil/', annotation.workspace_view, name='workspace_view'),
    path('dokumen/<int:doc_id>/halaman/<int:page>.png', annotation.page_image, name='page_image'),
    path('dokumen/<int:doc_id>/anotasi/', annotation.annotations, name='annotations'),
    path('dokumen/<int:doc_id>/unduh-koreksi/', annotation.download_corrected, name='download_corrected'),
    path('<int:quiz_id>/statistik/', stats.quiz_stats, name='quiz_stats'),
    path('<int:quiz_id>/ekspor.csv', stats.export_csv, name='export_csv'),
]
