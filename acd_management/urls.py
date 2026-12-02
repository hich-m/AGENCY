from django.urls import path
from . import views

urlpatterns = [
    path('acds/', views.acd_list_view, name='acd_list'),
    path('acds/new/', views.acd_create, name='acd_create'),
    path('acds/<int:acd_id>/', views.acd_detail, name='acd_detail'),
    path('acds/pending-tickets/', views.acd_pending_tickets, name='acd_pending_tickets'),
]
