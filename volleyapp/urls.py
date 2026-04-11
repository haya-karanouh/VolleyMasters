from django.urls import path
from . import views

urlpatterns = [
    path('', views.player_list, name='player_list'),
    path('add/', views.player_add, name='player_add'),
    path('edit/<int:pk>/', views.player_edit, name='player_edit'),
    path('delete/<int:pk>/', views.player_delete, name='player_delete'),
    path('teams/', views.team_list, name='team_list'),
    path('teams/add/', views.team_add, name='team_add'),
    path('teams/edit/<int:pk>/', views.team_edit, name='team_edit'),
    path('teams/archive/<int:pk>/', views.team_archive, name='team_archive'),
    path('bookings/', views.booking_list, name='booking_list'),
    path('bookings/cancel/<int:pk>/', views.booking_cancel, name='booking_cancel'),
    path('attendance/add/', views.attendance_add, name='attendance_add'),
]
