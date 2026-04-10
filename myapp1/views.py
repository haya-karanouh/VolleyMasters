from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from .models import Announcement, PracticeBooking, VoleyPlayer
from .forms import AnnouncementForm, EmailAuthenticationForm, PracticeBookingForm, ProfileUpdateForm, SignUpForm, VoleyPlayerForm


# Existing CRUD pages
def player_list(request):
    return redirect('players_roster')


@staff_required
def add_player(request):
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm()
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Add Player'})

@staff_required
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

@staff_required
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
        return redirect('home')

    if request.method == 'POST':
        form = EmailAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            ensure_profile(request.user)
            return redirect('home')
    else:
        form = EmailAuthenticationForm()

    return render(request, 'myapp1/login.html', {'form': form})


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            UserProfile.objects.get_or_create(user=user, defaults={'role': 'Player'})
            login(request, user)
            return redirect('home')
    else:
        form = SignUpForm()

    return render(request, 'myapp1/signup.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('home')


@login_required
def edit_profile_view(request):
    profile = ensure_profile(request.user)

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect(f"{reverse('edit_profile')}?updated=1")
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=profile)

    return render(request, 'myapp1/edit_profile.html', {
        'user_form': user_form,
        'profile_form': profile_form,
    })


def players_roster_view(request):
    players = VoleyPlayer.objects.all().order_by('team_name', 'name')
    return render(request, 'myapp1/players_roster.html', {'players': players})

def admin_panel_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_team':
            team_form = TeamForm(request.POST, prefix='team')
            court_form = CourtForm(prefix='court')

            if team_form.is_valid():
                team_form.save()
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

        if action == 'create_court':
            team_form = TeamForm(prefix='team')
            court_form = CourtForm(request.POST, prefix='court')

            if court_form.is_valid():
                court_form.save()
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

    return render_admin_panel(request)


@login_required
def update_user_role_view(request, user_id):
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

    return redirect('admin_panel')


@login_required
@staff_required
def deactivate_user_view(request, user_id):
    if not request.user.is_staff:
        raise PermissionDenied

    user = get_object_or_404(User, id=user_id, is_active=True)

    if request.method == 'POST' and user != request.user:
        user.is_active = False
        user.save(update_fields=['is_active'])

    return redirect('admin_panel')


@login_required
def update_court_availability_view(request, court_id):
    court = get_object_or_404(Court, id=court_id)

    if request.method == 'POST':
        requested_value = request.POST.get('is_available', 'false')
        court.is_available = requested_value == 'true'
        court.save(update_fields=['is_available'])

    return redirect('admin_panel')


def attendance_view(request):
    return render(request, 'myapp1/attendance.html')


def booking_view(request):
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')

        form = PracticeBookingForm(request.POST)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.coach = request.user
            booking.save()
            return redirect('booking')
    else:
        form = PracticeBookingForm()

    bookings = PracticeBooking.objects.select_related('coach')
    return render(request, 'myapp1/booking.html', {
        'form': form,
        'bookings': bookings,
    })


def announcements_view(request):
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')

        form = AnnouncementForm(request.POST)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.author = request.user
            announcement.save()
            return redirect('announcements')
    else:
        form = AnnouncementForm()

    announcements = Announcement.objects.filter(is_archived=False).select_related('author')
    return render(request, 'myapp1/announcements.html', {
        'form': form,
        'announcements': announcements,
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

    return redirect('announcements')


def dashboard_view(request):
    games = Game.objects.select_related('coach').prefetch_related('lineup_entries__player')
    game_form = GameForm() if request.user.is_authenticated and user_is_coach(request.user) else None

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')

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
                return redirect('dashboard')

    return render(request, 'myapp1/dashboard.html', {
        'games': games,
        'game_form': game_form,
        'can_manage_games': request.user.is_authenticated and user_is_coach(request.user),
    })


@login_required
def cancel_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_object_or_404(Game, id=game_id)

    if request.method == 'POST':
        game.status = 'Cancelled'
        game.save(update_fields=['status'])

    return redirect('dashboard')


@login_required
def delete_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_object_or_404(Game, id=game_id)

    if request.method == 'POST':
        game.delete()

    return redirect('dashboard')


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
