from django.db import models

class Team(models.Model):
    name = models.CharField(max_length=100)
    coach = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    year = models.IntegerField()
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

class Attendance(models.Model):
    player = models.ForeignKey('VoleyPlayer', on_delete=models.CASCADE, related_name='attendance')
    date = models.DateField()
    attended = models.BooleanField()

    class Meta:
        unique_together = ('player', 'date')
        ordering = ['-date']

    def __str__(self):
        return f"{self.player.name} - {self.date} ({'Present' if self.attended else 'Absent'})"

class Booking(models.Model):
    player = models.ForeignKey('VoleyPlayer', on_delete=models.CASCADE, related_name='bookings')
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='bookings')
    date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"{self.player.name} booking for {self.team.name} on {self.date}"

class VoleyPlayer(models.Model):
    name = models.CharField(max_length=100)
    position = models.CharField(max_length=50)
    salary = models.DecimalField(decimal_places=2, max_digits=10)
    date_joined = models.DateField()
    contact_person = models.CharField(max_length=100)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return self.name