from django import forms
from .models import VoleyPlayer, Team

class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ['name', 'coach', 'city', 'year', 'description']

class VoleyPlayerForm(forms.ModelForm):
    class Meta:
        model = VoleyPlayer
        fields = ['name', 'date_joined', 'position', 'salary', 'contact_person', 'team']
        widgets = {
            'team': forms.Select(attrs={'style': 'width:100%; padding:8px; margin-top:5px; border:1px solid #ccc; border-radius:6px; box-sizing:border-box; font-size:14px;'}),
        }
        labels = {
            'team': 'Team',
        }