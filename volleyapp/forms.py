from django import forms
from .models import VoleyPlayer, Team

class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ['name', 'coach', 'city', 'year', 'description']

class VoleyPlayerForm(forms.ModelForm):
    class Meta:
        model = VoleyPlayer
        fields = ['name', 'date_joined', 'position', 'salary', 'contact_person']