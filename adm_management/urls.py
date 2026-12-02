from django.urls import path
from . import views

urlpatterns = [
    path('adms/', views.adm_list, name='adm_list'),
    path('adms/new/', views.adm_create, name='adm_create'),
    path('adms/<int:adm_id>/', views.adm_detail, name='adm_detail'),
    path('adms/<int:adm_id>/dispute/', views.adm_dispute_create, name='adm_dispute_create'),
    path('adms/<int:adm_id>/allocate/', views.adm_payment_allocate, name='adm_payment_allocate'),
    path('payments/', views.payment_list, name='payment_list'),
    path('payments/new/', views.payment_create, name='payment_create'),
]
