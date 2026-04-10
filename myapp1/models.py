from django.db import models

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