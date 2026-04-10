from django.contrib import admin
from .models import Announcement, PracticeBooking, VoleyPlayer

admin.site.register(VoleyPlayer)
admin.site.register(PracticeBooking)
admin.site.register(Announcement)
