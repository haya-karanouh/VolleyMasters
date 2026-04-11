from django import forms
from django.core.exceptions import ValidationError
from .models import VoleyPlayer, Team, Attendance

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

class AttendanceForm(forms.ModelForm):
    attended = forms.BooleanField(required=False, label='Present')

    class Meta:
        model = Attendance
        fields = ['player', 'date', 'attended']
        widgets = {
            'player': forms.Select(attrs={'style': 'width:100%; padding:8px; margin-top:5px; border:1px solid #ccc; border-radius:6px; box-sizing:border-box; font-size:14px;'}),
            'date': forms.DateInput(attrs={'type': 'date', 'style': 'width:100%; padding:8px; margin-top:5px; border:1px solid #ccc; border-radius:6px; box-sizing:border-box; font-size:14px;'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        player = cleaned_data.get('player')
        date = cleaned_data.get('date')
        if player and date and Attendance.objects.filter(player=player, date=date).exists():
            raise ValidationError('Attendance for this player on this date already exists.')
        return cleaned_data