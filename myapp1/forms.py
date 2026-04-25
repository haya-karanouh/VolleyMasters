from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import (
    Announcement,
    AttendanceSession,
    ChatMessage,
    Court,
    Game,
    MatchStatistics,
    PracticeBooking,
    SmartTrainPlan,
    Team,
    UserProfile,
    VoleyPlayer,
    Drill,
)


COURT_DISPLAY_LABELS = {
    'Court 1': 'Main Court',
    'Court 2': 'Practice Court',
    'Court 3': 'Training Room',
}


def get_team_choices():
    choices = list(VoleyPlayer.TEAM_CHOICES)
    existing_values = {value for value, _ in choices}

    for team in Team.objects.filter(is_archived=False).order_by('name'):
        if team.name not in existing_values:
            choices.append((team.name, team.name))
            existing_values.add(team.name)

    return choices


def get_court_choices(available_only=False):
    queryset = Court.objects.all().order_by('name')
    if available_only:
        queryset = queryset.filter(is_available=True)

    if queryset.exists():
        return [
            (court.name, COURT_DISPLAY_LABELS.get(court.name, court.name))
            for court in queryset
        ]

    return [
        (value, COURT_DISPLAY_LABELS.get(value, label))
        for value, label in PracticeBooking.COURT_CHOICES
    ]


class SignUpForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'vm-input',
            'placeholder': 'John Doe',
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'vm-input',
            'placeholder': 'coach@team.com',
        }),
    )
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'vm-input',
            'placeholder': '********',
        }),
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            'class': 'vm-input',
            'placeholder': '********',
        }),
    )

    class Meta:
        model = User
        fields = ['full_name', 'email', 'password1', 'password2']

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        full_name = self.cleaned_data['full_name'].strip()
        name_parts = full_name.split(' ', 1)

        user.username = self.cleaned_data['email']
        user.email = self.cleaned_data['email']
        user.first_name = name_parts[0]
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''

        if commit:
            user.save()
        return user


class EmailAuthenticationForm(AuthenticationForm):
    INACTIVE_ACCOUNT_ERROR = 'This account has been deactivated. Please contact an administrator.'

    username = forms.CharField(
        label='Username or Email',
        widget=forms.TextInput(attrs={
            'class': 'vm-input',
            'placeholder': 'user or coach@team.com',
            'autofocus': True,
        }),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'vm-input',
            'placeholder': '********',
        }),
    )

    def clean(self):
        identifier = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')
        user = None

        if identifier and '@' in identifier:
            user = User.objects.filter(email__iexact=identifier).first()
            if user:
                self.cleaned_data['username'] = user.username
        elif identifier:
            user = User.objects.filter(username__iexact=identifier).first()

        if user and not user.is_active and user.check_password(password):
            raise forms.ValidationError(self.INACTIVE_ACCOUNT_ERROR)

        return super().clean()


class UserUpdateForm(forms.ModelForm):
    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'vm-input',
            'placeholder': 'John Doe',
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'vm-input',
            'placeholder': 'coach@team.com',
        }),
    )

    class Meta:
        model = User
        fields = ['full_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        full_name = self.instance.get_full_name().strip() if self.instance else ''
        if not full_name and self.instance:
            full_name = self.instance.username
        self.fields['full_name'].initial = full_name
        self.fields['email'].initial = self.instance.email if self.instance else ''

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        existing = User.objects.filter(username=email).exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError('Another account already uses this email.')
        return email

    def save(self, commit=True):
        user = self.instance
        full_name = self.cleaned_data['full_name'].strip()
        name_parts = full_name.split(' ', 1)

        user.username = self.cleaned_data['email']
        user.email = self.cleaned_data['email']
        user.first_name = name_parts[0]
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''

        if commit:
            user.save()
        return user


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['phone_number', 'bio', 'profile_picture']
        widgets = {
            'phone_number': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': '+961...',
            }),
            'bio': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 4,
                'placeholder': 'Write a short bio...',
            }),
            'profile_picture': forms.ClearableFileInput(attrs={
                'class': 'vm-input',
            }),
        }


class UserRoleForm(forms.Form):
    role = forms.ChoiceField(
        choices=UserProfile.ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'vm-input'})
    )


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Varsity B',
            }),
            'description': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 3,
                'placeholder': 'Describe this team...',
            }),
        }


class CourtForm(forms.ModelForm):
    class Meta:
        model = Court
        fields = ['name', 'location', 'is_available', 'notes']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Court 4',
            }),
            'location': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Main Sports Complex',
            }),
            'is_available': forms.CheckboxInput(),
            'notes': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 3,
                'placeholder': 'Availability notes...',
            }),
        }


class PracticeBookingForm(forms.ModelForm):
    CONFLICT_ERROR = 'That court is already booked during this time.'

    class Meta:
        model = PracticeBooking
        fields = ['team_name', 'court', 'date', 'start_time', 'end_time', 'purpose']
        widgets = {
            'team_name': forms.Select(attrs={'class': 'vm-input'}),
            'court': forms.Select(attrs={'class': 'vm-input'}),
            'date': forms.DateInput(attrs={'class': 'vm-input', 'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'class': 'vm-input', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'vm-input', 'type': 'time'}),
            'purpose': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Practice, Match, Strength...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['team_name'].choices = get_team_choices()
        self.fields['court'].choices = get_court_choices(available_only=True)

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get('date')
        court = cleaned_data.get('court')
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        if start_time and end_time and start_time >= end_time:
            raise forms.ValidationError('End time must be after start time.')

        if date and court and start_time and end_time:
            overlapping_bookings = PracticeBooking.objects.filter(
                date=date,
                court=court,
                start_time__lt=end_time,
                end_time__gt=start_time,
            )

            if self.instance and self.instance.pk:
                overlapping_bookings = overlapping_bookings.exclude(pk=self.instance.pk)

            if overlapping_bookings.exists():
                raise forms.ValidationError(self.CONFLICT_ERROR)

        return cleaned_data


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'category', 'team_name', 'message']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Tournament schedule update',
            }),
            'category': forms.Select(attrs={'class': 'vm-input'}),
            'team_name': forms.Select(attrs={'class': 'vm-input'}),
            'message': forms.Textarea(attrs={
                'class': 'vm-input',
                'placeholder': 'Share the update your team needs to know...',
                'rows': 5,
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['team_name'].choices = get_team_choices()


class AttendanceSessionForm(forms.ModelForm):
    team_name = forms.ChoiceField(widget=forms.Select(attrs={'class': 'vm-input'}))

    class Meta:
        model = AttendanceSession
        fields = ['team_name', 'session_name', 'session_date', 'notes']
        widgets = {
            'session_name': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Morning Practice or Match Day',
            }),
            'session_date': forms.DateInput(attrs={'class': 'vm-input', 'type': 'date'}),
            'notes': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 3,
                'placeholder': 'Optional attendance notes for training or game day...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['team_name'].choices = get_team_choices()


class GameForm(forms.ModelForm):
    COURT_CONFLICT_ERROR = 'That court is already reserved during this slot.'
    team_name = forms.ChoiceField(widget=forms.Select(attrs={'class': 'vm-input'}))
    court = forms.ChoiceField(
        required=False,
        widget=forms.Select(attrs={'class': 'vm-input'})
    )

    class Meta:
        model = Game
        fields = ['team_name', 'opponent', 'court', 'match_date', 'start_time', 'end_time', 'status', 'notes']
        widgets = {
            'opponent': forms.TextInput(attrs={
                'class': 'vm-input',
                'placeholder': 'Opponent team',
            }),
            'match_date': forms.DateInput(attrs={'class': 'vm-input', 'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'class': 'vm-input', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'vm-input', 'type': 'time'}),
            'status': forms.Select(attrs={'class': 'vm-input'}),
            'notes': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 3,
                'placeholder': 'Optional match notes...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['team_name'].choices = get_team_choices()
        self.fields['court'].choices = [('', 'No court assigned yet')] + get_court_choices(available_only=True)

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get('match_date')
        court = cleaned_data.get('court')
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        if start_time and end_time and start_time >= end_time:
            raise forms.ValidationError('End time must be after start time.')

        if date and court and start_time and end_time:
            overlapping_bookings = PracticeBooking.objects.filter(
                date=date,
                court=court,
                start_time__lt=end_time,
                end_time__gt=start_time,
            )
            overlapping_games = Game.objects.filter(
                match_date=date,
                court=court,
                start_time__lt=end_time,
                end_time__gt=start_time,
            )

            if self.instance and self.instance.pk:
                overlapping_games = overlapping_games.exclude(pk=self.instance.pk)

            if overlapping_bookings.exists() or overlapping_games.exists():
                raise forms.ValidationError(self.COURT_CONFLICT_ERROR)

        return cleaned_data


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
            'name': forms.TextInput(attrs={'class': 'vm-input'}),
            'dateJoined': forms.DateInput(
                attrs={'class': 'vm-input', 'type': 'date'},
                format='%Y-%m-%d'
            ),
            'position': forms.TextInput(attrs={'class': 'vm-input'}),
            'jersey_number': forms.TextInput(attrs={'class': 'vm-input'}),
            'team_name': forms.Select(attrs={'class': 'vm-input'}),
            'status': forms.Select(attrs={'class': 'vm-input'}),
            'salary': forms.NumberInput(attrs={'class': 'vm-input'}),
            'contactPerson': forms.TextInput(attrs={'class': 'vm-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['team_name'].choices = get_team_choices()
        self.fields['dateJoined'].input_formats = ['%Y-%m-%d']

    def clean(self):
        cleaned_data = super().clean()
        jersey_number = (cleaned_data.get('jersey_number') or '').strip()
        team_name = cleaned_data.get('team_name')

        if jersey_number and team_name:
            duplicate_players = VoleyPlayer.objects.filter(
                team_name=team_name,
                jersey_number=jersey_number,
            )

            if self.instance and self.instance.pk:
                duplicate_players = duplicate_players.exclude(pk=self.instance.pk)

            if duplicate_players.exists():
                self.add_error(
                    'jersey_number',
                    'This jersey number is already taken for that team.',
                )

        return cleaned_data


class PlayerStatisticsForm(forms.ModelForm):
    class Meta:
        model = VoleyPlayer
        fields = [
            'total_aces',
            'total_blocks',
            'serve_percentage',
            'win_rate',
            'total_kills',
            'total_receptions',
            'total_digs',
            'service_aces',
        ]
        widgets = {
            'total_aces': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
            'total_blocks': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
            'serve_percentage': forms.NumberInput(attrs={'class': 'vm-input', 'step': '0.01', 'min': '0'}),
            'win_rate': forms.NumberInput(attrs={'class': 'vm-input', 'step': '0.01', 'min': '0'}),
            'total_kills': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
            'total_receptions': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
            'total_digs': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
            'service_aces': forms.NumberInput(attrs={'class': 'vm-input', 'min': '0'}),
        }


class MatchStatisticsForm(forms.ModelForm):
    """Form for creating and editing match statistics."""
    
    class Meta:
        model = MatchStatistics
        fields = ['player', 'game', 'points_scored', 'assists', 'blocks', 'aces', 'errors']
        widgets = {
            'player': forms.Select(attrs={'class': 'vm-input'}),
            'game': forms.Select(attrs={'class': 'vm-input'}),
            'points_scored': forms.NumberInput(attrs={
                'class': 'vm-input',
                'min': '0',
                'placeholder': '0'
            }),
            'assists': forms.NumberInput(attrs={
                'class': 'vm-input',
                'min': '0',
                'placeholder': '0'
            }),
            'blocks': forms.NumberInput(attrs={
                'class': 'vm-input',
                'min': '0',
                'placeholder': '0'
            }),
            'aces': forms.NumberInput(attrs={
                'class': 'vm-input',
                'min': '0',
                'placeholder': '0'
            }),
            'errors': forms.NumberInput(attrs={
                'class': 'vm-input',
                'min': '0',
                'placeholder': '0'
            }),
        }


class ChatMessageForm(forms.ModelForm):
    class Meta:
        model = ChatMessage
        fields = ['body']
        widgets = {
            'body': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 3,
                'placeholder': 'Write your message...',
            }),
        }

class DrillForm(forms.ModelForm):
    class Meta:
        model = Drill
        fields = ['title', 'description']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'vm-input', 'placeholder': 'Drill Title'}),
            'description': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 6,
                'placeholder': 'Describe the drill, steps, and goals...',
            }),
        }


class SmartTrainPlanForm(forms.ModelForm):
    class Meta:
        model = SmartTrainPlan
        fields = ['saved_plan']
        widgets = {
            'saved_plan': forms.Textarea(attrs={
                'class': 'vm-input',
                'rows': 16,
                'placeholder': 'Adjust the generated SmartTrain plan before saving...',
            }),
        }
