from django.db import models

class VoleyPlayer(models.Model):
    name = models.CharField(max_length=100)
    position = models.CharField(max_length=50)
    salary = models.DecimalField(decimal_places=2, max_digits=10)
    date_joined = models.DateField()
    contact_person = models.CharField(max_length=100)

    def __str__(self):
        return self.name