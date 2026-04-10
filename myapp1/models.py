from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

class VoleyPlayer(models.Model):
    STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Injured', 'Injured'),
    ]

    TEAM_CHOICES = [
        ('Varsity A', 'Varsity A'),
        ('JV Team', 'JV Team'),
        ('U17-Club', 'U17-Club'),
    ]

    name = models.CharField(max_length=100)
    dateJoined = models.DateField()
    position = models.CharField(max_length=50)
    jersey_number = models.CharField(max_length=10, blank=True, null=True)
    team_name = models.CharField(max_length=50, choices=TEAM_CHOICES, default='Varsity A')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    salary = models.DecimalField(max_digits=10, decimal_places=2)
    contactPerson = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class PracticeBooking(models.Model):
    COURT_CHOICES = [
        ('Court 1', 'Court 1'),
        ('Court 2', 'Court 2'),
        ('Court 3', 'Court 3'),
    ]

    TEAM_CHOICES = VoleyPlayer.TEAM_CHOICES

    coach = models.ForeignKey(User, on_delete=models.CASCADE, related_name='practice_bookings')
    team_name = models.CharField(max_length=50, choices=TEAM_CHOICES)
    court = models.CharField(max_length=30, choices=COURT_CHOICES)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    purpose = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'start_time']

    def __str__(self):
        return f'{self.team_name} - {self.court} on {self.date}'


class Announcement(models.Model):
    CATEGORY_CHOICES = [
        ('Practice', 'Practice'),
        ('Tournament', 'Tournament'),
        ('Parents', 'Parents'),
        ('General', 'General'),
    ]

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='announcements')
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='General')
    team_name = models.CharField(max_length=50, choices=VoleyPlayer.TEAM_CHOICES, default='Varsity A')
    message = models.TextField()
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title
class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    profile_picture = models.ImageField(upload_to='profile_pictures/', blank=True, null=True)

    def __str__(self):
        return f"{self.user.username} Profile"


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    UserProfile.objects.get_or_create(user=instance)