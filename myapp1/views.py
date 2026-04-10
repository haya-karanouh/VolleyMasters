from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied

from .models import Announcement, PracticeBooking, VoleyPlayer
from .forms import AnnouncementForm, EmailAuthenticationForm, PracticeBookingForm, ProfileUpdateForm, SignUpForm, VoleyPlayerForm


def staff_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped_view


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

# New VolleyMasters pages
def home_view(request):
    return render(request, 'myapp1/home.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = EmailAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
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
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect(f"{reverse('edit_profile')}?updated=1")
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, 'myapp1/edit_profile.html', {'form': form})


def players_roster_view(request):
    players = VoleyPlayer.objects.all()
    return render(request, 'myapp1/players_roster.html', {'players': players})

@staff_required
def admin_panel_view(request):
    users = User.objects.order_by('username')
    return render(request, 'myapp1/admin_panel.html', {'users': users})


@login_required
@staff_required
def deactivate_user_view(request, user_id):

    user = get_object_or_404(User, id=user_id, is_active=True)

    if request.method == 'POST' and user != request.user:
        user.is_active = False
        user.save(update_fields=['is_active'])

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
    return render(request, 'myapp1/dashboard.html')


def court_visualization_view(request):
    return render(request, 'myapp1/court_visualization.html')

def staff_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped_view