from django.shortcuts import render, redirect, get_object_or_404
from .models import VoleyPlayer
from .forms import VoleyPlayerForm


# Existing CRUD pages
def player_list(request):
    players = VoleyPlayer.objects.all()
    return render(request, 'myapp1/player_list.html', {'players': players})


def add_player(request):
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm()
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Add Player'})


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


def delete_player(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        player.delete()
        return redirect('players_roster')
    return render(request, 'myapp1/player_confirm_delete.html', {'player': player})

# New VolleyMasters pages
def home_view(request):
    is_logged_in = request.session.get('is_demo_logged_in', False)
    return render(request, 'myapp1/home.html', {'is_logged_in': is_logged_in})


def login_view(request):
    if request.method == 'POST':
        request.session['is_demo_logged_in'] = True
        return redirect('home')
    return render(request, 'myapp1/login.html')


def signup_view(request):
    if request.method == 'POST':
        request.session['is_demo_logged_in'] = True
        return redirect('home')
    return render(request, 'myapp1/signup.html')


def logout_view(request):
    request.session['is_demo_logged_in'] = False
    return redirect('home')


def players_roster_view(request):
    players = VoleyPlayer.objects.all()
    return render(request, 'myapp1/players_roster.html', {'players': players})


def admin_panel_view(request):
    return render(request, 'myapp1/admin_panel.html')


def attendance_view(request):
    return render(request, 'myapp1/attendance.html')


def booking_view(request):
    return render(request, 'myapp1/booking.html')


def announcements_view(request):
    return render(request, 'myapp1/announcements.html')


def dashboard_view(request):
    return render(request, 'myapp1/dashboard.html')


def court_visualization_view(request):
    return render(request, 'myapp1/court_visualization.html')