from django.shortcuts import render, redirect, get_object_or_404
from .models import VoleyPlayer
from .forms import VoleyPlayerForm

def player_list(request):
    players = VoleyPlayer.objects.all()
    return render(request, 'myapp1/player_list.html', {'players': players})

def add_player(request):
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('player_list')
    else:
        form = VoleyPlayerForm()
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Add Player'})

def update_player(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST, instance=player)
        if form.is_valid():
            form.save()
            return redirect('player_list')
    else:
        form = VoleyPlayerForm(instance=player)
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Update Player'})

def delete_player(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        player.delete()
        return redirect('player_list')
    return render(request, 'myapp1/player_confirm_delete.html', {'player': player})