from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .models import (
    Announcement,
    AttendanceRecord,
    AttendanceSession,
    Court,
    Game,
    GameLineup,
    PracticeBooking,
    Team,
    UserProfile,
    VoleyPlayer,
)
from .forms import (
    AnnouncementForm,
    AttendanceSessionForm,
    CourtForm,
    EmailAuthenticationForm,
    GameForm,
    PracticeBookingForm,
    ProfileUpdateForm,
    SignUpForm,
    TeamForm,
    UserUpdateForm,
    VoleyPlayerForm,
)


def ensure_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def user_is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def user_is_coach(user):
    if not user.is_authenticated:
        return False
    if user_is_admin(user):
        return True
    profile = ensure_profile(user)
    return profile.role == 'Coach'


def user_can_manage_game(user, game):
    return user_is_admin(user) or (user.is_authenticated and game.coach_id == user.id)


def user_can_manage_attendance_session(user, session):
    return user_is_admin(user) or (user.is_authenticated and session.coach_id == user.id)


def build_game_lineup(game):
    GameLineup.objects.filter(game=game).delete()

    players = VoleyPlayer.objects.filter(
        status='Active',
        team_name=game.team_name,
    ).order_by('name')

    for index, player in enumerate(players[:12], start=1):
        GameLineup.objects.create(
            game=game,
            player=player,
            assigned_position=player.position,
            jersey_snapshot=player.jersey_number or '',
            display_order=index,
        )


def build_attendance_records(session):
    AttendanceRecord.objects.filter(session=session).delete()

    players = VoleyPlayer.objects.filter(
        status='Active',
        team_name=session.team_name,
    ).order_by('name')

    for player in players:
        AttendanceRecord.objects.create(
            session=session,
            player=player,
            status='Absent',
        )


def get_manageable_game(request, game_id):
    queryset = Game.objects.all()
    if not user_is_admin(request.user):
        queryset = queryset.filter(coach=request.user)
    return get_object_or_404(queryset, id=game_id)

def user_can_manage_booking(user, booking):
    return user_is_admin(user) or (user.is_authenticated and booking.coach_id == user.id)


def get_manageable_booking(request, booking_id):
    queryset = PracticeBooking.objects.all()
    if not user_is_admin(request.user):
        queryset = queryset.filter(coach=request.user)
    return get_object_or_404(queryset, id=booking_id)

def render_admin_panel(request, team_form=None, court_form=None):
    users = User.objects.order_by('username')
    for user_account in users:
        ensure_profile(user_account)

    context = {
        'users': users,
        'teams': Team.objects.filter(is_archived=False).order_by('name'),
        'archived_teams': Team.objects.filter(is_archived=True).order_by('name'),
        'courts': Court.objects.all(),
        'team_form': team_form or TeamForm(prefix='team'),
        'court_form': court_form or CourtForm(prefix='court'),
        'role_choices': UserProfile.ROLE_CHOICES,
    }
    return render(request, 'myapp1/admin_panel.html', context)


def get_safe_redirect(request, fallback_name='dashboard'):
    redirect_to = request.POST.get('next') or request.GET.get('next')
    if redirect_to and url_has_allowed_host_and_scheme(
        redirect_to,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect_to
    return reverse(fallback_name)


def player_list(request):
    return redirect('players_roster')


@login_required
def add_player(request):
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm()
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Add Player'})


@login_required
def update_player(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST, instance=player)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm(instance=player)
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Update Player'})


@login_required
def delete_player(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        player.delete()
        return redirect('players_roster')
    return render(request, 'myapp1/player_confirm_delete.html', {'player': player})


def home_view(request):
    if request.user.is_authenticated:
        ensure_profile(request.user)
    return render(request, 'myapp1/home.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = EmailAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            ensure_profile(request.user)
            messages.success(request, f"Welcome back, {request.user.get_full_name() or request.user.username}.")
            return redirect(get_safe_redirect(request))
    else:
        form = EmailAuthenticationForm()

    return render(request, 'myapp1/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            UserProfile.objects.get_or_create(user=user, defaults={'role': 'Player'})
            login(request, user)
            messages.success(request, 'Your account is ready. Welcome to VolleyMasters.')
            return redirect('dashboard')
    else:
        form = SignUpForm()

    return render(request, 'myapp1/signup.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')


@login_required
def edit_profile_view(request):
    profile = ensure_profile(request.user)

    if request.method == 'POST':
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(request.POST, request.FILES, instance=profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('edit_profile')
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=profile)

    return render(request, 'myapp1/edit_profile.html', {
        'profile': profile,
        'user_form': user_form,
        'profile_form': profile_form,
    })


def players_roster_view(request):
    players = VoleyPlayer.objects.all().order_by('team_name', 'name')
    return render(request, 'myapp1/players_roster.html', {'players': players})


@login_required
def admin_panel_view(request):
    if not user_is_admin(request.user):
        raise PermissionDenied

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_team':
            team_form = TeamForm(request.POST, prefix='team')
            court_form = CourtForm(prefix='court')

            if team_form.is_valid():
                team_form.save()
                messages.success(request, 'Team created successfully.')
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

        if action == 'create_court':
            team_form = TeamForm(prefix='team')
            court_form = CourtForm(request.POST, prefix='court')

            if court_form.is_valid():
                court_form.save()
                messages.success(request, 'Court created successfully.')
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

    return render_admin_panel(request)


@login_required
def update_user_role_view(request, user_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    user_account = get_object_or_404(User, id=user_id)
    profile = ensure_profile(user_account)

    if request.method == 'POST':
        role = request.POST.get('role')
        valid_roles = {choice[0] for choice in UserProfile.ROLE_CHOICES}

        if role in valid_roles:
            profile.role = role
            profile.save(update_fields=['role'])

            if not user_account.is_superuser:
                user_account.is_staff = role == 'Admin'
                user_account.save(update_fields=['is_staff'])
            messages.success(request, f'Updated role for {user_account.get_full_name() or user_account.username}.')

    return redirect('admin_panel')


@login_required
def deactivate_user_view(request, user_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    user = get_object_or_404(User, id=user_id, is_active=True)

    if request.method == 'POST' and user != request.user:
        user.is_active = False
        user.save(update_fields=['is_active'])
        messages.success(request, f'{user.get_full_name() or user.username} has been deactivated.')

    return redirect('admin_panel')


@login_required
def update_court_availability_view(request, court_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    court = get_object_or_404(Court, id=court_id)

    if request.method == 'POST':
        requested_value = request.POST.get('is_available', 'false')
        court.is_available = requested_value == 'true'
        court.save(update_fields=['is_available'])
        state = 'available' if court.is_available else 'unavailable'
        messages.success(request, f'{court.name} is now marked {state}.')

    return redirect('admin_panel')


@login_required
def attendance_view(request):
    can_manage_attendance = user_is_coach(request.user)
    session_form = AttendanceSessionForm() if can_manage_attendance else None
    sessions = AttendanceSession.objects.select_related('coach').prefetch_related('records__player')

    selected_session = None
    selected_session_id = request.GET.get('session')
    if selected_session_id:
        selected_session = get_object_or_404(
            AttendanceSession.objects.prefetch_related('records__player'),
            id=selected_session_id,
        )
    elif sessions:
        selected_session = sessions[0]

    if request.method == 'POST':
        if not can_manage_attendance:
            raise PermissionDenied

        action = request.POST.get('action')

        if action == 'create_session':
            session_form = AttendanceSessionForm(request.POST)
            if session_form.is_valid():
                with transaction.atomic():
                    session = session_form.save(commit=False)
                    session.coach = request.user
                    session.save()
                    build_attendance_records(session)
                messages.success(request, 'Attendance session created.')
                return redirect(f"{reverse('attendance')}?session={session.id}")
        elif action == 'save_attendance':
            session = get_object_or_404(
                AttendanceSession.objects.prefetch_related('records__player'),
                id=request.POST.get('session_id'),
            )
            if not user_can_manage_attendance_session(request.user, session):
                raise PermissionDenied

            valid_statuses = {choice[0] for choice in AttendanceRecord.STATUS_CHOICES}
            with transaction.atomic():
                for record in session.records.all():
                    submitted_status = request.POST.get(f'attendance_{record.id}')
                    if submitted_status in valid_statuses:
                        record.status = submitted_status
                        record.save(update_fields=['status'])
            messages.success(request, 'Attendance updated.')
            return redirect(f"{reverse('attendance')}?session={session.id}")

    weekly_sessions = AttendanceSession.objects.prefetch_related('records').all()[:8]
    total_sessions = weekly_sessions.count()
    total_records = sum(session.records.count() for session in weekly_sessions)
    present_like_total = sum(
        session.records.filter(status__in=['Present', 'Late']).count()
        for session in weekly_sessions
    )
    late_total = sum(session.records.filter(status='Late').count() for session in weekly_sessions)
    excused_total = sum(session.records.filter(status='Excused').count() for session in weekly_sessions)
    average_attendance = round((present_like_total / total_records) * 100) if total_records else 0

    session_summaries = []
    for session in sessions[:5]:
        session_records = session.records.all()
        record_count = len(session_records)
        if record_count:
            attendance_rate = round(
                (sum(1 for record in session_records if record.status in ['Present', 'Late']) / record_count) * 100
            )
        else:
            attendance_rate = 0
        session_summaries.append((session, attendance_rate))

    selected_records = selected_session.records.select_related('player') if selected_session else []
    can_manage_selected_session = bool(
        selected_session and user_can_manage_attendance_session(request.user, selected_session)
    )

    return render(request, 'myapp1/attendance.html', {
        'can_manage_attendance': can_manage_attendance,
        'can_manage_selected_session': can_manage_selected_session,
        'session_form': session_form,
        'sessions': sessions,
        'session_summaries': session_summaries,
        'selected_session': selected_session,
        'selected_records': selected_records,
        'attendance_status_choices': AttendanceRecord.STATUS_CHOICES,
        'stats': {
            'total_sessions': total_sessions,
            'average_attendance': average_attendance,
            'late_total': late_total,
            'excused_total': excused_total,
        },
    })


@login_required
def booking_view(request):
    can_create_booking = user_is_coach(request.user)
    manageable_booking_ids = set()

    if request.method == 'POST':
        if not user_is_coach(request.user):
            raise PermissionDenied

        form = PracticeBookingForm(request.POST)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.coach = request.user
            booking.save()
            messages.success(request, 'Practice booking created successfully.')
            return redirect('booking')
    else:
        form = PracticeBookingForm()

    bookings = PracticeBooking.objects.select_related('coach').order_by('date', 'start_time')
    manageable_booking_ids = {
        booking.id for booking in bookings if user_can_manage_booking(request.user, booking)
    }

    return render(request, 'myapp1/booking.html', {
        'form': form,
        'bookings': bookings,
        'can_create_booking': can_create_booking,
        'manageable_booking_ids': manageable_booking_ids,
    })

@login_required
def edit_booking_view(request, booking_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    booking = get_manageable_booking(request, booking_id)

    if request.method == 'POST':
        form = PracticeBookingForm(request.POST, instance=booking)
        if form.is_valid():
            updated_booking = form.save(commit=False)
            updated_booking.coach = booking.coach
            updated_booking.save()
            messages.success(request, 'Booking updated successfully.')
            return redirect('booking')
    else:
        form = PracticeBookingForm(instance=booking)

    return render(request, 'myapp1/booking_form.html', {
        'form': form,
        'booking': booking,
        'title': 'Edit Booking',
        'submit_label': 'Save Booking Changes',
    })


@login_required
def archive_team_view(request, team_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    team = get_object_or_404(Team, id=team_id, is_archived=False)

    if request.method == 'POST':
        team.is_archived = True
        team.save(update_fields=['is_archived'])
        messages.success(request, f'{team.name} has been archived.')

    return redirect('admin_panel')

def announcements_view(request):
    can_create_announcement = request.user.is_authenticated and user_is_coach(request.user)

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        if not user_is_coach(request.user):
            raise PermissionDenied

        form = AnnouncementForm(request.POST)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.author = request.user
            announcement.save()
            messages.success(request, 'Announcement shared successfully.')
            return redirect('announcements')
    else:
        form = AnnouncementForm()

    announcements = Announcement.objects.filter(is_archived=False).select_related('author')
    return render(request, 'myapp1/announcements.html', {
        'form': form,
        'announcements': announcements,
        'can_create_announcement': can_create_announcement,
    })


@login_required
def edit_announcement_view(request, announcement_id):
    announcement = get_object_or_404(
        Announcement,
        id=announcement_id,
        author=request.user,
    )

    if request.method == 'POST':
        form = AnnouncementForm(request.POST, instance=announcement)
        if form.is_valid():
            form.save()
            messages.success(request, 'Announcement updated successfully.')
            return redirect('announcements')
    else:
        form = AnnouncementForm(instance=announcement)

    return render(request, 'myapp1/announcement_form.html', {
        'form': form,
        'announcement': announcement,
    })


@login_required
def archive_announcement_view(request, announcement_id):
    announcement = get_object_or_404(
        Announcement,
        id=announcement_id,
        author=request.user,
        is_archived=False,
    )

    if request.method == 'POST':
        announcement.is_archived = True
        announcement.save(update_fields=['is_archived'])
        messages.success(request, 'Announcement archived.')

    return redirect('announcements')


@login_required
def dashboard_view(request):
    profile = ensure_profile(request.user)
    games = Game.objects.select_related('coach').prefetch_related('lineup_entries__player')
    game_form = GameForm() if request.user.is_authenticated and user_is_coach(request.user) else None
    manageable_game_ids = {
        game.id for game in games if user_can_manage_game(request.user, game)
    }

    if request.method == 'POST':
        if not user_is_coach(request.user):
            raise PermissionDenied

        action = request.POST.get('action')
        if action == 'create_game':
            game_form = GameForm(request.POST)
            if game_form.is_valid():
                with transaction.atomic():
                    game = game_form.save(commit=False)
                    game.coach = request.user
                    game.save()
                    build_game_lineup(game)
                messages.success(request, 'Game created successfully.')
                return redirect('dashboard')

    return render(request, 'myapp1/dashboard.html', {
        'games': games,
        'game_form': game_form,
        'profile': profile,
        'can_manage_games': request.user.is_authenticated and user_is_coach(request.user),
        'manageable_game_ids': manageable_game_ids,
    })


@login_required
def cancel_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        game.status = 'Cancelled'
        game.save(update_fields=['status'])
        messages.success(request, 'Game cancelled successfully.')

    return redirect('dashboard')


@login_required
def delete_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        game.delete()
        messages.success(request, 'Game deleted successfully.')

    return redirect('dashboard')


@login_required
def edit_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        form = GameForm(request.POST, instance=game)
        if form.is_valid():
            with transaction.atomic():
                updated_game = form.save()
                build_game_lineup(updated_game)
            messages.success(request, 'Game details updated successfully.')
            return redirect('dashboard')
    else:
        form = GameForm(instance=game)

    return render(request, 'myapp1/game_form.html', {
        'form': form,
        'game': game,
        'title': 'Edit Game Details',
        'submit_label': 'Save Game Details',
    })


@login_required
def game_lineup_view(request, game_id):
    game = get_object_or_404(Game.objects.select_related('coach'), id=game_id)
    lineup_entries = game.lineup_entries.select_related('player')
    return render(request, 'myapp1/game_lineup.html', {
        'game': game,
        'lineup_entries': lineup_entries,
    })


def court_visualization_view(request):
    return render(request, 'myapp1/court_visualization.html')
