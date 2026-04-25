from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from myapp1.models import (
    Announcement,
    AttendanceRecord,
    AttendanceSession,
    Court,
    Game,
    GameLineup,
    Payment,
    PracticeBooking,
    Team,
    UserProfile,
    VoleyPlayer,
)


TEAM_CONFIGS = [
    {
        'name': 'Varsity A',
        'description': 'Top competition squad focused on league play and tournament preparation.',
        'players': [
            ('Maya Haddad', 'Setter', '2'),
            ('Lynn Saab', 'Libero', '4'),
            ('Nour Farah', 'Outside Hitter', '7'),
            ('Rita Khoury', 'Middle Blocker', '9'),
            ('Dana Nasser', 'Opposite', '11'),
            ('Lea Abou Jaoude', 'Outside Hitter', '12'),
            ('Mia Chehab', 'Middle Blocker', '14'),
            ('Jana Tawk', 'Defensive Specialist', '16'),
            ('Sara El Hajj', 'Setter', '18'),
            ('Tala Karam', 'Outside Hitter', '20'),
        ],
    },
    {
        'name': 'Under 18',
        'description': 'High-potential under-18 squad balancing skill development and match readiness.',
        'players': [
            ('Yara Ghosn', 'Setter', '1'),
            ('Celine Matar', 'Libero', '3'),
            ('Lina Majdalani', 'Outside Hitter', '5'),
            ('Nadine Issa', 'Middle Blocker', '6'),
            ('Joelle Sfeir', 'Opposite', '8'),
            ('Farah Salame', 'Outside Hitter', '10'),
            ('Mira Aoun', 'Middle Blocker', '13'),
            ('Lara Hobeika', 'Defensive Specialist', '15'),
            ('Raneem Fakih', 'Setter', '17'),
            ('Naya Bitar', 'Outside Hitter', '19'),
        ],
    },
    {
        'name': 'JV Team',
        'description': 'Junior varsity group building team chemistry and transition play.',
        'players': [
            ('Aya Rahal', 'Setter', '21'),
            ('Tia Francis', 'Libero', '22'),
            ('Lynn Doumit', 'Outside Hitter', '23'),
            ('Elissa Gergi', 'Middle Blocker', '24'),
            ('Sandy Wehbe', 'Opposite', '25'),
            ('Mila Kassis', 'Outside Hitter', '26'),
            ('Joy Boutros', 'Middle Blocker', '27'),
            ('Tina Atallah', 'Defensive Specialist', '28'),
            ('Nour Chidiac', 'Setter', '29'),
            ('Lara Asmar', 'Outside Hitter', '30'),
        ],
    },
    {
        'name': 'Development Squad',
        'description': 'Emerging players focusing on fundamentals, movement, and confidence building.',
        'players': [
            ('Rita Fadel', 'Setter', '31'),
            ('Mia Tohme', 'Libero', '32'),
            ('Celine Hajal', 'Outside Hitter', '33'),
            ('Jana Karam', 'Middle Blocker', '34'),
            ('Lea Saba', 'Opposite', '35'),
            ('Samar Nehme', 'Outside Hitter', '36'),
            ('Nour Daher', 'Middle Blocker', '37'),
            ('Tala Freiha', 'Defensive Specialist', '38'),
            ('Dana Mitri', 'Setter', '39'),
            ('Yasmina Nohra', 'Outside Hitter', '40'),
        ],
    },
]

COACH_CONFIGS = {
    'Varsity A': [
        ('Noah', 'Haddad', 'Head Coach'),
        ('Rami', 'Azar', 'Assistant Coach'),
    ],
    'Under 18': [
        ('Layla', 'Khoury', 'Head Coach'),
        ('Maya', 'Helou', 'Assistant Coach'),
    ],
    'JV Team': [
        ('Karim', 'Mansour', 'Head Coach'),
    ],
    'Development Squad': [
        ('Tania', 'Sakr', 'Head Coach'),
    ],
}

PARENT_CONFIGS = [
    ('Hala', 'Haddad', 'Varsity A', 'Maya Haddad'),
    ('Mireille', 'Ghosn', 'Under 18', 'Yara Ghosn'),
]

COURT_CONFIGS = [
    ('Court 1', 'Main Sports Complex', True, 'Primary showcase court for match-day demos.'),
    ('Court 2', 'Main Sports Complex', True, 'Used for parallel training and scrimmage demos.'),
    ('Court 3', 'Auxiliary Hall', True, 'Reserved for development and recovery sessions.'),
]

FORMATION_COORDINATES = [
    (20, 72),
    (50, 72),
    (80, 72),
    (20, 38),
    (50, 38),
    (80, 38),
]

DEMO_PLAYER_AVATAR_FILES = {
    'Maya Haddad': 'demo_avatar_1.svg',
    'Lynn Saab': 'demo_avatar_2.svg',
    'Yara Ghosn': 'demo_avatar_3.svg',
    'Celine Matar': 'demo_avatar_4.svg',
    'Aya Rahal': 'demo_avatar_5.svg',
    'Rita Fadel': 'demo_avatar_6.svg',
}


class Command(BaseCommand):
    help = 'Seed realistic VolleyMasters demo data using the Django ORM.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset-demo',
            action='store_true',
            help='Delete previously seeded demo records before recreating them.',
        )

    def handle(self, *args, **options):
        self.ensure_migrations_applied()

        with transaction.atomic():
            if options['reset_demo']:
                self.reset_demo_data()

            teams = self.seed_teams()
            players_by_team = self.seed_players()
            users = self.seed_users(players_by_team)
            self.seed_courts()
            self.seed_bookings(users)
            self.seed_announcements(users)
            self.seed_attendance(users, players_by_team)
            self.seed_games(users, players_by_team)
            self.seed_payments(players_by_team)

        self.stdout.write(self.style.SUCCESS('Demo data is ready.'))
        self.stdout.write('Login credentials:')
        self.stdout.write('  Admin: demo.admin@volleymasters.test / DemoPass123!')
        self.stdout.write('  Coach example: coach.varsitya.1@volleymasters.test / DemoPass123!')
        self.stdout.write('  Player example: player.varsitya.1@volleymasters.test / DemoPass123!')
        self.stdout.write('  Parent example: parent.hala.haddad@volleymasters.test / DemoPass123!')

    def ensure_migrations_applied(self):
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if pending:
            raise CommandError(
                'There are unapplied migrations. Run "./../my_env/bin/python manage.py migrate" before seeding demo data.'
            )

    def reset_demo_data(self):
        demo_usernames = ['demo.admin@volleymasters.test']

        for team_config in TEAM_CONFIGS:
            slug = self.slugify_team(team_config['name'])
            demo_usernames.extend(
                f'coach.{slug}.{index}@volleymasters.test'
                for index in range(1, len(COACH_CONFIGS[team_config['name']]) + 1)
            )
            demo_usernames.extend(
                f'player.{slug}.{index}@volleymasters.test'
                for index in range(1, len(team_config['players']) + 1)
            )

        for first_name, last_name, _, _ in PARENT_CONFIGS:
            demo_usernames.append(
                f"parent.{first_name.lower()}.{last_name.lower()}@volleymasters.test"
            )

        User.objects.filter(username__in=demo_usernames).delete()
        Team.objects.filter(name__in=[config['name'] for config in TEAM_CONFIGS]).delete()
        Court.objects.filter(name__in=[config[0] for config in COURT_CONFIGS]).delete()
        VoleyPlayer.objects.filter(name__in=self.all_demo_player_names()).delete()

    def seed_teams(self):
        teams = {}
        for config in TEAM_CONFIGS:
            team, _ = Team.objects.update_or_create(
                name=config['name'],
                defaults={
                    'description': config['description'],
                    'is_archived': False,
                },
            )
            teams[team.name] = team
        return teams

    def seed_players(self):
        players_by_team = {}
        joined_on = date(2025, 9, 1)

        for team_index, config in enumerate(TEAM_CONFIGS):
            team_players = []
            for player_index, (name, position, jersey_number) in enumerate(config['players'], start=1):
                player, _ = VoleyPlayer.objects.update_or_create(
                    name=name,
                    defaults={
                        'dateJoined': joined_on + timedelta(days=team_index * 5 + player_index),
                        'position': position,
                        'jersey_number': jersey_number,
                        'team_name': config['name'],
                        'status': 'Active' if player_index not in {8} else 'Injured',
                        'salary': Decimal('0.00'),
                        'contactPerson': f'{config["name"]} Staff',
                        'total_aces': 8 + player_index + team_index,
                        'total_blocks': 6 + (player_index % 5) + team_index,
                        'serve_percentage': Decimal(str(72 + ((player_index + team_index) % 15))),
                        'win_rate': Decimal(str(58 + ((player_index * 3 + team_index) % 22))),
                        'total_kills': 18 + player_index * 2,
                        'total_receptions': 12 + player_index,
                        'total_digs': 10 + player_index,
                        'service_aces': 4 + (player_index % 6),
                    },
                )
                team_players.append(player)
            players_by_team[config['name']] = team_players

        return players_by_team

    def seed_users(self, players_by_team):
        users = {}
        password = 'DemoPass123!'

        admin_user = self.upsert_user(
            username='demo.admin@volleymasters.test',
            email='demo.admin@volleymasters.test',
            first_name='Demo',
            last_name='Admin',
            password=password,
            is_staff=True,
            is_superuser=False,
        )
        self.upsert_profile(
            user=admin_user,
            role='Admin',
            team_name='',
            linked_player=None,
        )
        users['admin'] = admin_user

        coaches_by_team = {}
        for team_name, coaches in COACH_CONFIGS.items():
            slug = self.slugify_team(team_name)
            team_coaches = []
            for index, (first_name, last_name, title) in enumerate(coaches, start=1):
                coach = self.upsert_user(
                    username=f'coach.{slug}.{index}@volleymasters.test',
                    email=f'coach.{slug}.{index}@volleymasters.test',
                    first_name=first_name,
                    last_name=last_name,
                    password=password,
                    is_staff=False,
                    is_superuser=False,
                )
                self.upsert_profile(
                    user=coach,
                    role='Coach',
                    team_name=team_name,
                    linked_player=None,
                    bio=f'{title} for {team_name}.',
                )
                team_coaches.append(coach)
            coaches_by_team[team_name] = team_coaches
        users['coaches'] = coaches_by_team

        player_users = {}
        for team_name, players in players_by_team.items():
            slug = self.slugify_team(team_name)
            team_player_users = []
            for index, player in enumerate(players, start=1):
                first_name, last_name = self.split_name(player.name)
                player_user = self.upsert_user(
                    username=f'player.{slug}.{index}@volleymasters.test',
                    email=f'player.{slug}.{index}@volleymasters.test',
                    first_name=first_name,
                    last_name=last_name,
                    password=password,
                    is_staff=False,
                    is_superuser=False,
                )
                self.upsert_profile(
                    user=player_user,
                    role='Player',
                    team_name=team_name,
                    linked_player=player,
                    bio=f'{player.position} on {team_name}.',
                    demo_avatar_filename=DEMO_PLAYER_AVATAR_FILES.get(player.name),
                )
                team_player_users.append(player_user)
            player_users[team_name] = team_player_users
        users['players'] = player_users

        parent_users = []
        for first_name, last_name, team_name, player_name in PARENT_CONFIGS:
            linked_player = VoleyPlayer.objects.get(name=player_name, team_name=team_name)
            parent_user = self.upsert_user(
                username=f'parent.{first_name.lower()}.{last_name.lower()}@volleymasters.test',
                email=f'parent.{first_name.lower()}.{last_name.lower()}@volleymasters.test',
                first_name=first_name,
                last_name=last_name,
                password=password,
                is_staff=False,
                is_superuser=False,
            )
            self.upsert_profile(
                user=parent_user,
                role='Parent',
                team_name=team_name,
                linked_player=linked_player,
                bio=f'Parent contact for {linked_player.name}.',
            )
            parent_users.append(parent_user)
        users['parents'] = parent_users

        return users

    def seed_courts(self):
        for name, location, is_available, notes in COURT_CONFIGS:
            Court.objects.update_or_create(
                name=name,
                defaults={
                    'location': location,
                    'is_available': is_available,
                    'notes': notes,
                },
            )

    def seed_bookings(self, users):
        today = timezone.localdate()
        booking_specs = [
            ('Varsity A', 2, 'Court 1', time(17, 0), time(19, 0), 'Serve receive and transition tempo'),
            ('Under 18', 3, 'Court 2', time(16, 0), time(18, 0), 'Blocking footwork and first-ball sideout'),
            ('JV Team', 4, 'Court 3', time(18, 0), time(20, 0), 'Scrimmage and defensive coverage'),
            ('Development Squad', 5, 'Court 1', time(15, 30), time(17, 0), 'Foundations clinic and controlled reps'),
        ]

        for team_name, day_offset, court_name, start_time, end_time, purpose in booking_specs:
            PracticeBooking.objects.update_or_create(
                coach=users['coaches'][team_name][0],
                team_name=team_name,
                court=court_name,
                date=today + timedelta(days=day_offset),
                start_time=start_time,
                defaults={
                    'end_time': end_time,
                    'purpose': purpose,
                },
            )

    def seed_announcements(self, users):
        now_stamp = timezone.localtime().strftime('%b %d')
        announcement_specs = [
            (
                'Varsity A',
                users['coaches']['Varsity A'][0],
                'Practice',
                f'Varsity A Prep Session {now_stamp}',
                'Tomorrow we will focus on serve pressure, transition speed, and end-of-set execution.',
            ),
            (
                'Under 18',
                users['coaches']['Under 18'][0],
                'Parents',
                f'Under 18 Parent Update {now_stamp}',
                'Please arrive 15 minutes early on match day for warm-up check-in and jersey confirmation.',
            ),
            (
                'JV Team',
                users['coaches']['JV Team'][0],
                'Tournament',
                f'JV Weekend Tournament Plan {now_stamp}',
                'Rotation cards and opponent notes are posted. Be ready for a full morning block.',
            ),
            (
                'Development Squad',
                users['coaches']['Development Squad'][0],
                'General',
                f'Development Squad Weekly Focus {now_stamp}',
                'This week highlights platform control, communication, and confidence during free-ball plays.',
            ),
        ]

        for team_name, author, category, title, message in announcement_specs:
            Announcement.objects.update_or_create(
                author=author,
                title=title,
                defaults={
                    'category': category,
                    'team_name': team_name,
                    'message': message,
                    'is_archived': False,
                },
            )

    def seed_attendance(self, users, players_by_team):
        today = timezone.localdate()
        status_cycle = ['Present', 'Present', 'Late', 'Present', 'Excused', 'Present', 'Absent', 'Present', 'Late', 'Present']

        for team_name, players in players_by_team.items():
            session, _ = AttendanceSession.objects.update_or_create(
                coach=users['coaches'][team_name][0],
                team_name=team_name,
                session_name=f'{team_name} Weekly Training',
                session_date=today - timedelta(days=2),
                defaults={
                    'notes': 'Demo attendance session with realistic participation patterns.',
                },
            )

            for index, player in enumerate(players):
                AttendanceRecord.objects.update_or_create(
                    session=session,
                    player=player,
                    defaults={
                        'status': status_cycle[index % len(status_cycle)],
                    },
                )

    def seed_games(self, users, players_by_team):
        today = timezone.localdate()
        game_specs = [
            ('Varsity A', 'Beirut Falcons', 'Court 1', 6, time(19, 0), time(21, 0)),
            ('Under 18', 'Cedars Juniors', 'Court 2', 7, time(17, 0), time(19, 0)),
            ('JV Team', 'North Coast Waves', 'Court 3', 8, time(18, 0), time(20, 0)),
            ('Development Squad', 'Metro Sparks', 'Court 1', 9, time(16, 0), time(18, 0)),
        ]

        for team_name, opponent, court_name, day_offset, start_time, end_time in game_specs:
            game, _ = Game.objects.update_or_create(
                coach=users['coaches'][team_name][0],
                team_name=team_name,
                opponent=opponent,
                match_date=today + timedelta(days=day_offset),
                start_time=start_time,
                defaults={
                    'court': court_name,
                    'end_time': end_time,
                    'status': 'Scheduled',
                    'notes': 'Seeded demo game for dashboard and court visualization.',
                },
            )
            self.rebuild_lineup(game, players_by_team[team_name][:6])

    def seed_payments(self, players_by_team):
        base_month = timezone.localdate().replace(day=1)
        month_specs = [
            (-1, Decimal('145.00')),
            (0, Decimal('150.00')),
            (1, Decimal('155.00')),
        ]

        for team_index, (team_name, players) in enumerate(players_by_team.items()):
            for player_index, player in enumerate(players):
                for month_offset, base_amount in month_specs:
                    target_month = self.shift_month(base_month, month_offset)
                    month_label = target_month.strftime('%B %Y')
                    due_date = self.month_end(target_month)
                    amount = base_amount + Decimal(team_index * 5)
                    is_paid = month_offset < 0 or (month_offset == 0 and player_index % 3 != 0)
                    payment_method = 'desk' if is_paid and player_index % 2 == 0 else ('card' if is_paid else '')
                    paid_at = (
                        timezone.make_aware(datetime.combine(due_date - timedelta(days=3), time(12, 0)))
                        if is_paid else None
                    )

                    Payment.objects.update_or_create(
                        player=player,
                        month=month_label,
                        defaults={
                            'amount': amount,
                            'due_date': due_date,
                            'is_paid': is_paid,
                            'payment_method': payment_method,
                            'paid_at': paid_at,
                        },
                    )

    def rebuild_lineup(self, game, players):
        GameLineup.objects.filter(game=game).delete()

        for index, player in enumerate(players, start=1):
            formation_x, formation_y = FORMATION_COORDINATES[(index - 1) % len(FORMATION_COORDINATES)]
            GameLineup.objects.create(
                game=game,
                player=player,
                assigned_position=player.position,
                jersey_snapshot=player.jersey_number or '',
                display_order=index,
                formation_x=formation_x,
                formation_y=formation_y,
                match_aces=index % 4,
                match_blocks=(index + 1) % 3,
                match_kills=3 + index,
                match_receptions=2 + index,
                match_digs=1 + index,
                match_service_aces=index % 2,
            )

    def upsert_user(self, username, email, first_name, last_name, password, is_staff, is_superuser):
        user, created = User.objects.get_or_create(username=username)
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        user.is_staff = is_staff
        user.is_superuser = is_superuser
        user.is_active = True
        user.set_password(password)
        user.save()
        return user

    def upsert_profile(self, user, role, team_name, linked_player, bio='', demo_avatar_filename=None):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.role = role
        profile.team_name = team_name
        profile.linked_player = linked_player
        profile.bio = bio
        profile.phone_number = profile.phone_number or '+96170000000'
        if demo_avatar_filename:
            profile.profile_picture.name = f'profile_pictures/{demo_avatar_filename}'
        profile.save()
        return profile

    def all_demo_player_names(self):
        return [name for config in TEAM_CONFIGS for name, _, _ in config['players']]

    def slugify_team(self, team_name):
        return team_name.lower().replace(' ', '').replace('-', '')

    def split_name(self, full_name):
        parts = full_name.split(' ', 1)
        return parts[0], parts[1] if len(parts) > 1 else ''

    def shift_month(self, month_start, offset):
        shifted = month_start
        if offset > 0:
            for _ in range(offset):
                shifted = (shifted.replace(day=28) + timedelta(days=4)).replace(day=1)
        elif offset < 0:
            for _ in range(abs(offset)):
                shifted = (shifted - timedelta(days=1)).replace(day=1)
        return shifted

    def month_end(self, month_start):
        return (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
