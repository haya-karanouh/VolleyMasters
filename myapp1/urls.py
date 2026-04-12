from django.urls import path
from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
    path('edit-profile/', views.edit_profile_view, name='edit_profile'),

    path('players-roster/', views.players_roster_view, name='players_roster'),
    path('admin-panel/', views.admin_panel_view, name='admin_panel'),
    path('admin-panel/users/<int:user_id>/role/', views.update_user_role_view, name='update_user_role'),
    path('admin-panel/users/<int:user_id>/deactivate/', views.deactivate_user_view, name='deactivate_user'),
    path('admin-panel/courts/<int:court_id>/availability/', views.update_court_availability_view, name='update_court_availability'),
    path('admin-panel/teams/<int:team_id>/archive/', views.archive_team_view, name='archive_team'),

    path('attendance/', views.attendance_view, name='attendance'),
    path('booking/', views.booking_view, name='booking'),
    path('booking/<int:booking_id>/edit/', views.edit_booking_view, name='edit_booking'),
    path('announcements/', views.announcements_view, name='announcements'),
    path('announcements/<int:announcement_id>/edit/', views.edit_announcement_view, name='edit_announcement'),
    path('announcements/<int:announcement_id>/archive/', views.archive_announcement_view, name='archive_announcement'),

    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('games/<int:game_id>/edit/', views.edit_game_view, name='edit_game'),
    path('games/<int:game_id>/cancel/', views.cancel_game_view, name='cancel_game'),
    path('games/<int:game_id>/delete/', views.delete_game_view, name='delete_game'),
    path('games/<int:game_id>/lineup/', views.game_lineup_view, name='game_lineup'),
    path('court-visualization/', views.court_visualization_view, name='court_visualization'),

    path('player-list/', views.player_list, name='player_list'),
    path('add/', views.add_player, name='add_player'),
    path('update/<int:player_id>/', views.update_player, name='update_player'),
    path('delete/<int:player_id>/', views.delete_player, name='delete_player'),
]