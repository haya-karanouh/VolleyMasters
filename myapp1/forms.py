from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from .models import Announcement, PracticeBooking, UserProfile, VoleyPlayer
from django.contrib.auth.forms import SetPasswordForm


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
        if len(name_parts) > 1:
            user.last_name = name_parts[1]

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
                'placeholder': 'Serve receive, scrimmage, conditioning...',
            }),
        }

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
class StyledSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].widget.attrs.update({
            'class': 'vm-input',
            'placeholder': '********',
        })
        self.fields['new_password2'].widget.attrs.update({
            'class': 'vm-input',
            'placeholder': '********',
        })
class ProfileUpdateForm(forms.ModelForm):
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
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={
            'class': 'vm-input',
        }),
    )

    class Meta:
        model = User
        fields = ['email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance and self.instance.pk:
            full_name = f"{self.instance.first_name} {self.instance.last_name}".strip()
            self.fields['full_name'].initial = full_name
            self.fields['email'].initial = self.instance.email

            profile, _ = UserProfile.objects.get_or_create(user=self.instance)
            self.fields['profile_picture'].initial = profile.profile_picture

    def clean_email(self):
        email = self.cleaned_data['email'].lower()

        email_exists = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists()
        username_exists = User.objects.filter(username__iexact=email).exclude(pk=self.instance.pk).exists()

        if email_exists or username_exists:
            raise forms.ValidationError('An account with this email already exists.')

        return email

    def save(self, commit=True):
        user = super().save(commit=False)

        full_name = self.cleaned_data['full_name'].strip()
        name_parts = full_name.split(' ', 1)
        email = self.cleaned_data['email']

        user.username = email
        user.email = email
        user.first_name = name_parts[0] if name_parts else ''
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''

        if commit:
            user.save()

            profile, _ = UserProfile.objects.get_or_create(user=user)
            if self.cleaned_data.get('profile_picture'):
                profile.profile_picture = self.cleaned_data['profile_picture']
                profile.save()

        return user

    class Meta:
        model = User
        fields = ['email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance and self.instance.pk:
            full_name = f"{self.instance.first_name} {self.instance.last_name}".strip()
            self.fields['full_name'].initial = full_name
            self.fields['email'].initial = self.instance.email

    def clean_email(self):
        email = self.cleaned_data['email'].lower()

        email_exists = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists()
        username_exists = User.objects.filter(username__iexact=email).exclude(pk=self.instance.pk).exists()

        if email_exists or username_exists:
            raise forms.ValidationError('An account with this email already exists.')

        return email

    def save(self, commit=True):
        user = super().save(commit=False)

        full_name = self.cleaned_data['full_name'].strip()
        name_parts = full_name.split(' ', 1)
        email = self.cleaned_data['email']

        user.username = email
        user.email = email
        user.first_name = name_parts[0] if name_parts else ''
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''

        if commit:
            user.save()

        return user
