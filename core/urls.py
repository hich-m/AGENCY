from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('tickets/', views.ticket_list, name='ticket_list'),
    path('tickets/new/', views.ticket_create, name='ticket_create'),
    path('tickets/<str:ticket_number>/', views.ticket_detail, name='ticket_detail'),
    path('acd-list/', views.acd_list_manage, name='acd_list_manage'),
]
