from django import forms
from .models import VoleyPlayer

class VoleyPlayerForm(forms.ModelForm):
    class Meta:
        model = VoleyPlayer
        fields = [
            'name',
            'dateJoined',
            'position',
            'jersey_number',
            'team_name',
            'status',
            'salary',
            'contactPerson',
        ]
        widgets = {
            'dateJoined': forms.DateInput(attrs={'type': 'date'}),
        }