from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('pending-approval/', views.pending_approval_view, name='pending_approval'),
    path('logout/', views.logout_view, name='logout'),
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='myapp1/password_reset_form.html',
            email_template_name='myapp1/password_reset_email.html',
            subject_template_name='myapp1/password_reset_subject.txt',
            success_url='/password-reset/done/',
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
            success_url='/reset/complete/',
        ),
        name='password_reset_confirm',
    ),
    path(
        'reset/complete/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='myapp1/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),
    path('edit-profile/', views.edit_profile_view, name='edit_profile'),

    path('players-roster/', views.players_roster_view, name='players_roster'),
    path('admin-panel/', views.admin_panel_view, name='admin_panel'),
    path('admin-panel/users/<int:user_id>/role/', views.update_user_role_view, name='update_user_role'),
    path('admin-panel/users/<int:user_id>/deactivate/', views.deactivate_user_view, name='deactivate_user'),
    path('admin-panel/courts/<int:court_id>/availability/', views.update_court_availability_view, name='update_court_availability'),
    path('admin-panel/teams/<int:team_id>/archive/', views.archive_team_view, name='archive_team'),

    path('attendance/', views.attendance_view, name='attendance'),
    path('booking/', views.booking_view, name='booking'),
    path('booking/<int:booking_id>/edit/', views.edit_booking, name='edit_booking'),
    path('payments/', views.payments_view, name='payments'),
    path('notifications/', views.notifications_view, name='notifications'),
    path('notifications/<int:notification_id>/read/', views.mark_notification_read_view, name='mark_notification_read'),
    path('chat/', views.chat_list_view, name='chat_list'),
    path('chat/<int:thread_id>/', views.chat_thread_view, name='chat_thread'),
    path('announcements/', views.announcements_view, name='announcements'),
    path('announcements/<int:announcement_id>/reply/', views.announcement_reply_chat_view, name='announcement_reply_chat'),
    path('announcements/<int:announcement_id>/read/', views.mark_announcement_read_view, name='mark_announcement_read'),
    path('announcements/<int:announcement_id>/edit/', views.edit_announcement_view, name='edit_announcement'),
    path('announcements/<int:announcement_id>/archive/', views.archive_announcement_view, name='archive_announcement'),

    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('dashboard/export-statistics/', views.export_statistics_view, name='export_statistics'),
    path('games/<int:game_id>/edit/', views.edit_game_view, name='edit_game'),
    path('games/<int:game_id>/cancel/', views.cancel_game_view, name='cancel_game'),
    path('games/<int:game_id>/delete/', views.delete_game_view, name='delete_game'),
    path('games/<int:game_id>/lineup/', views.game_lineup_view, name='game_lineup'),
    path('court-visualization/', views.court_visualization_view, name='court_visualization'),
    path('smarttrain/', views.smarttrain_view, name='smarttrain'),

    path('player-list/', views.player_list, name='player_list'),
    path('players/<int:player_id>/stats/', views.player_stats_view, name='player_stats'),
    path('players/<int:player_id>/stats/update/', views.update_player_statistics, name='update_player_statistics'),
    path('add/', views.add_player, name='add_player'),
    path('update/<int:player_id>/', views.update_player, name='update_player'),
    path('delete/<int:player_id>/', views.delete_player, name='delete_player'),

    path('match-statistics/', views.match_statistics_view, name='match_statistics'),
    path('match-statistics/list/', views.match_statistics_list_view, name='match_statistics_list'),
    path('ai-drill-review/', views.ai_drill_review_view, name='ai_drill_review'),
    path('assign-role/<int:user_id>/', views.assign_user_role, name='assign_user_role'),
    path('drills/<int:drill_id>/edit/', views.edit_drill_view, name='edit_drill'),
]
