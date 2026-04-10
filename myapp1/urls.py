from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
from . import views

urlpatterns = [
    # Home + auth
    path('', views.home_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'), 


    # Password reset (demo-friendly)
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='myapp1/password_reset_form.html',
            email_template_name='myapp1/password_reset_email.txt',
            subject_template_name='myapp1/password_reset_subject.txt',
            success_url=reverse_lazy('password_reset_done'),
        ),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='myapp1/password_reset_done.html',
        ),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='myapp1/password_reset_confirm.html',
            success_url=reverse_lazy('password_reset_complete'),
        ),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='myapp1/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),

    # Sprint 1 / roster pages
    path('players-roster/', views.players_roster_view, name='players_roster'),
    path('admin-panel/', views.admin_panel_view, name='admin_panel'),
    path('admin-panel/users/<int:user_id>/deactivate/', views.deactivate_user_view, name='deactivate_user'),

    # Other pages
    path('attendance/', views.attendance_view, name='attendance'),
    path('booking/', views.booking_view, name='booking'),
    path('announcements/', views.announcements_view, name='announcements'),
    path('announcements/<int:announcement_id>/edit/', views.edit_announcement_view, name='edit_announcement'),
    path('announcements/<int:announcement_id>/archive/', views.archive_announcement_view, name='archive_announcement'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('court-visualization/', views.court_visualization_view, name='court_visualization'),

    # Existing CRUD pages
    path('player-list/', views.player_list, name='player_list'),
    path('add/', views.add_player, name='add_player'),
    path('update/<int:player_id>/', views.update_player, name='update_player'),
    path('delete/<int:player_id>/', views.delete_player, name='delete_player'),
]
