from django.db import models
from django.contrib.auth.models import User


class VoleyPlayer(models.Model):
    STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Injured', 'Injured'),
    ]

    TEAM_CHOICES = [
        ('Varsity A', 'Varsity A'),
        ('Under 18', 'Under 18'),
        ('JV Team', 'JV Team'),
        ('U17-Club', 'U17-Club'),
        ('Development Squad', 'Development Squad'),
    ]

    name = models.CharField(max_length=100)
    dateJoined = models.DateField()
    position = models.CharField(max_length=50)
    jersey_number = models.CharField(max_length=10, blank=True, null=True)
    team_name = models.CharField(max_length=50, choices=TEAM_CHOICES, default='Varsity A')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    contactPerson = models.CharField(max_length=100, blank=True)
    total_aces = models.PositiveIntegerField(default=0)
    total_blocks = models.PositiveIntegerField(default=0)
    serve_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    win_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    total_kills = models.PositiveIntegerField(default=0)
    total_receptions = models.PositiveIntegerField(default=0)
    total_digs = models.PositiveIntegerField(default=0)
    service_aces = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['team_name', 'jersey_number'],
                condition=models.Q(jersey_number__isnull=False) & ~models.Q(jersey_number=''),
                name='unique_jersey_number_per_team',
            ),
        ]

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('Pending', 'Pending'),
        ('Player', 'Player'),
        ('Parent', 'Parent'),
        ('Coach', 'Coach'),
        ('Admin', 'Admin'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone_number = models.CharField(max_length=20, blank=True)
    bio = models.TextField(blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='Pending')
    team_name = models.CharField(
        max_length=50,
        choices=VoleyPlayer.TEAM_CHOICES,
        blank=True,
        default=''
    )
    profile_picture = models.ImageField(upload_to='profile_pictures/', blank=True, null=True)

    linked_player = models.ForeignKey(
        VoleyPlayer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_users'
    )

    @property
    def topbar_display_name(self):
        first_name = (self.user.first_name or '').strip()
        if first_name:
            return first_name.split()[0]
        return self.user.username

    @property
    def topbar_avatar_url(self):
        if self.profile_picture:
            return self.profile_picture.url

        if self.linked_player:
            linked_profile_with_picture = self.linked_player.linked_users.exclude(
                id=self.id
            ).exclude(
                profile_picture=''
            ).exclude(
                profile_picture__isnull=True
            ).first()
            if linked_profile_with_picture and linked_profile_with_picture.profile_picture:
                return linked_profile_with_picture.profile_picture.url

        return ''

    def __str__(self):
        return f"{self.user.username} - {self.role}"


class AdminActivityLog(models.Model):
    admin_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='admin_activity_logs',
    )
    action = models.CharField(max_length=120)
    target_type = models.CharField(max_length=50, blank=True)
    target_label = models.CharField(max_length=150, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.admin_user.username} - {self.action}"


class Team(models.Model):
    name = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True)
    is_archived = models.BooleanField(default=False)
                                      
    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Court(models.Model):
    name = models.CharField(max_length=50, unique=True)
    location = models.CharField(max_length=120)
    is_available = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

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


class Payment(models.Model):
    PAYMENT_METHODS = [
        ('card', 'Card'),
        ('desk', 'Pay at Desk'),
    ]

    player = models.ForeignKey(VoleyPlayer, on_delete=models.CASCADE, related_name='payments')
    month = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=6, decimal_places=2)
    is_paid = models.BooleanField(default=False)
    due_date = models.DateField()
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=10, choices=PAYMENT_METHODS, blank=True)

    class Meta:
        ordering = ['-due_date', '-id']
        unique_together = ('player', 'month')

    def __str__(self):
        return f'{self.player.name} - {self.month}'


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


class AnnouncementRead(models.Model):
    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name='read_receipts',
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='announcement_reads',
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-read_at']
        unique_together = ('announcement', 'user')

    def __str__(self):
        return f"{self.user.username} read {self.announcement.title}"


class AttendanceSession(models.Model):
    coach = models.ForeignKey(User, on_delete=models.CASCADE, related_name='attendance_sessions')
    team_name = models.CharField(max_length=50)
    session_name = models.CharField(max_length=120)
    session_date = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-session_date', '-created_at']

    def __str__(self):
        return f"{self.team_name} - {self.session_name}"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = [
        ('Present', 'Present'),
        ('Late', 'Late'),
        ('Excused', 'Excused'),
        ('Absent', 'Absent'),
    ]

    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name='records')
    player = models.ForeignKey(VoleyPlayer, on_delete=models.CASCADE, related_name='attendance_records')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Absent')

    class Meta:
        ordering = ['player__name']
        unique_together = ('session', 'player')

    def __str__(self):
        return f"{self.session} - {self.player.name}: {self.status}"


class Game(models.Model):
    STATUS_CHOICES = [
        ('Scheduled', 'Scheduled'),
        ('Cancelled', 'Cancelled'),
    ]

    coach = models.ForeignKey(User, on_delete=models.CASCADE, related_name='games')
    team_name = models.CharField(max_length=50)
    opponent = models.CharField(max_length=100)
    court = models.CharField(max_length=50, blank=True)
    match_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Scheduled')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['match_date', 'start_time']

    def __str__(self):
        return f"{self.team_name} vs {self.opponent}"


class GameLineup(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='lineup_entries')
    player = models.ForeignKey(VoleyPlayer, on_delete=models.CASCADE, related_name='lineup_entries')
    assigned_position = models.CharField(max_length=50)
    jersey_snapshot = models.CharField(max_length=10, blank=True)
    display_order = models.PositiveIntegerField(default=1)
    formation_x = models.PositiveSmallIntegerField(default=50)
    formation_y = models.PositiveSmallIntegerField(default=50)
    match_aces = models.PositiveIntegerField(default=0)
    match_blocks = models.PositiveIntegerField(default=0)
    match_kills = models.PositiveIntegerField(default=0)
    match_receptions = models.PositiveIntegerField(default=0)
    match_digs = models.PositiveIntegerField(default=0)
    match_service_aces = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'player__name']
        unique_together = ('game', 'player')

    def __str__(self):
        return f"{self.game} - {self.player.name}"

class MatchStatistics(models.Model):
    player = models.ForeignKey(
        VoleyPlayer,
        on_delete=models.CASCADE,
        related_name='match_statistics'
    )
    game = models.ForeignKey(
        Game,
        on_delete=models.CASCADE,
        related_name='player_statistics'
    )

    points_scored = models.PositiveIntegerField(default=0)
    assists = models.PositiveIntegerField(default=0)
    blocks = models.PositiveIntegerField(default=0)
    aces = models.PositiveIntegerField(default=0)
    errors = models.PositiveIntegerField(default=0)

    successful_serves = models.PositiveIntegerField(default=0)
    serve_attempts = models.PositiveIntegerField(default=0)
    game_won = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def serve_percentage(self):
        if self.serve_attempts == 0:
            return 0
        return round((self.successful_serves / self.serve_attempts) * 100, 2)

    class Meta:
        ordering = ['-game__match_date', 'player__name']
        unique_together = ('player', 'game')

    def __str__(self):
        return f"{self.player.name} - {self.game} ({self.points_scored} pts)"


class Drill(models.Model):
    """A volleyball drill, either AI-generated or coach-created."""
    title = models.CharField(max_length=120)
    description = models.TextField()
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='drills')
    is_ai_generated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class SmartTrainPlan(models.Model):
    player = models.OneToOneField(
        VoleyPlayer,
        on_delete=models.CASCADE,
        related_name='smarttrain_plan',
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='smarttrain_plans',
    )
    team_name = models.CharField(max_length=50, blank=True)
    analysis_date = models.DateField(null=True, blank=True)
    attendance_summary = models.TextField(blank=True)
    performance_summary = models.TextField(blank=True)
    generated_plan = models.TextField(blank=True)
    saved_plan = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['player__team_name', 'player__name']

    def __str__(self):
        return f"SmartTrain Plan - {self.player.name}"

from django.conf import settings


class ChatThread(models.Model):
    THREAD_TYPE_CHOICES = [
        ('team', 'Team'),
        ('direct', 'Direct'),
    ]

    title = models.CharField(max_length=120)
    thread_type = models.CharField(max_length=20, choices=THREAD_TYPE_CHOICES)
    team_name = models.CharField(max_length=50, blank=True)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='chat_threads', blank=True)
    related_announcement = models.ForeignKey(
        'Announcement',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='chat_threads',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', 'title']

    def __str__(self):
        return self.title


class ChatMessage(models.Model):
    thread = models.ForeignKey(ChatThread, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_messages')
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.sender} in {self.thread}'


class AnnouncementReply(models.Model):
    announcement = models.ForeignKey(
        'Announcement',
        on_delete=models.CASCADE,
        related_name='replies'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )
    content = models.TextField(db_column='message')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Reply by {self.user} on {self.announcement}"
    
