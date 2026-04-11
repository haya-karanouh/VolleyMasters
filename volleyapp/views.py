from django.db.models import Count, Q, Case, When, Value, FloatField, ExpressionWrapper, F
from django.shortcuts import render, redirect, get_object_or_404
from .models import VoleyPlayer, Team, Booking
from .forms import VoleyPlayerForm, TeamForm, AttendanceForm

def team_list(request):
    active_teams = Team.objects.filter(is_active=True)
    return render(request, 'volleyapp/team_list.html', {'teams': active_teams})

def team_archive(request, pk):
    team = get_object_or_404(Team, pk=pk)
    if request.method == 'POST':
        team.is_active = False
        team.save(update_fields=['is_active'])
    return redirect('team_list')

def team_edit(request, pk):
    team = get_object_or_404(Team, pk=pk)
    if request.method == 'POST':
        form = TeamForm(request.POST, instance=team)
        if form.is_valid():
            form.save()
            return redirect('team_list')
    else:
        form = TeamForm(instance=team)
    return render(request, 'volleyapp/team_form.html', {'form': form, 'title': 'Edit Team'})

def team_add(request):
    if request.method == 'POST':
        form = TeamForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('team_list')
    else:
        form = TeamForm()
    return render(request, 'volleyapp/team_form.html', {'form': form, 'title': 'Add Team'})

def player_list(request):
    search_query = request.GET.get('search', '').strip()
    selected_team_id = request.GET.get('team', '').strip()
    selected_position = request.GET.get('position', '').strip()

    players = VoleyPlayer.objects.select_related('team').annotate(
        total_sessions=Count('attendance'),
        attended_sessions=Count('attendance', filter=Q(attendance__attended=True)),
    )

    if search_query:
        players = players.filter(name__icontains=search_query)
    if selected_team_id:
        players = players.filter(team_id=selected_team_id)
    if selected_position:
        players = players.filter(position=selected_position)

    players = players.annotate(
        attendance_rate=Case(
            When(total_sessions=0, then=Value(None)),
            default=ExpressionWrapper(
                F('attended_sessions') * Value(100.0) / F('total_sessions'),
                output_field=FloatField(),
            ),
            output_field=FloatField(),
        )
    ).order_by('name')
    teams = Team.objects.all()
    positions = VoleyPlayer.objects.order_by('position').values_list('position', flat=True).distinct()

    context = {
        'players': players,
        'teams': teams,
        'positions': positions,
        'search_query': search_query,
        'selected_team_id': selected_team_id,
        'selected_position': selected_position,
    }
    return render(request, 'volleyapp/player_list.html', context)


def attendance_add(request):
    if request.method == 'POST':
        form = AttendanceForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('player_list')
    else:
        form = AttendanceForm()
    return render(request, 'volleyapp/attendance_form.html', {'form': form, 'title': 'Add Attendance'})


def booking_list(request):
    bookings = Booking.objects.select_related('player', 'team').filter(is_active=True).order_by('-date')
    return render(request, 'volleyapp/booking_list.html', {'bookings': bookings})


def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    if request.method == 'POST':
        booking.is_active = False
        booking.save(update_fields=['is_active'])
    return redirect('booking_list')


def player_add(request):
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('player_list')
    else:
        form = VoleyPlayerForm()
    return render(request, 'volleyapp/player_form.html', {'form': form, 'title': 'Add Player'})

def player_edit(request, pk):
    player = get_object_or_404(VoleyPlayer, pk=pk)
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST, instance=player)
        if form.is_valid():
            form.save()
            return redirect('player_list')
    else:
        form = VoleyPlayerForm(instance=player)
    return render(request, 'volleyapp/player_form.html', {'form': form, 'title': 'Edit Player'})

def player_delete(request, pk):
    player = get_object_or_404(VoleyPlayer, pk=pk)
    if request.method == 'POST':
        player.delete()
        return redirect('player_list')
    return render(request, 'volleyapp/player_confirm_delete.html', {'player': player})