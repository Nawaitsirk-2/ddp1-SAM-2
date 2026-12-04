from django.urls import path

from . import views

urlpatterns = [
    path('', views.appeal_list, name='appeal_list'),
    path('ajukan/<int:doc_id>/', views.submit_appeal, name='submit_appeal'),
    path('tinjau/<int:appeal_id>/', views.review_appeal, name='review_appeal'),
]
