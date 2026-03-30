from django.shortcuts import render, redirect, get_object_or_404
from .models import VoleyPlayer
from .forms import VoleyPlayerForm

def player_list(request):
    all_players = VoleyPlayer.objects.all()
    return render(request, 'volleyapp/player_list.html', {'players': all_players})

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