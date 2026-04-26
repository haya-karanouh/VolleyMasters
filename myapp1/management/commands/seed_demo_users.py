from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from myapp1.models import Team, UserProfile, VoleyPlayer


DEMO_PASSWORD = 'DemoPass123!'


class Command(BaseCommand):
    help = 'Create or update the four default VolleyMasters demo login accounts.'

    def handle(self, *args, **options):
        varsity_team = self.ensure_team(
            'Varsity A',
            'Top competition squad focused on league play and tournament preparation.',
        )
        maya_haddad = self.ensure_player(
            name='Maya Haddad',
            team_name=varsity_team.name,
            position='Setter',
            jersey_number='2',
        )

        admin_user = self.upsert_user(
            username='demo.admin@volleymasters.test',
            email='demo.admin@volleymasters.test',
            first_name='Demo',
            last_name='Admin',
            password=DEMO_PASSWORD,
            is_staff=True,
            is_superuser=False,
        )
        self.upsert_profile(
            user=admin_user,
            role='Admin',
            team_name='',
            linked_player=None,
        )

        coach_user = self.upsert_user(
            username='coach.varsitya.1@volleymasters.test',
            email='coach.varsitya.1@volleymasters.test',
            first_name='Noah',
            last_name='Haddad',
            password=DEMO_PASSWORD,
            is_staff=False,
            is_superuser=False,
        )
        self.upsert_profile(
            user=coach_user,
            role='Coach',
            team_name='Varsity A',
            linked_player=None,
            bio='Head Coach for Varsity A.',
        )

        player_user = self.upsert_user(
            username='player.varsitya.1@volleymasters.test',
            email='player.varsitya.1@volleymasters.test',
            first_name='Maya',
            last_name='Haddad',
            password=DEMO_PASSWORD,
            is_staff=False,
            is_superuser=False,
        )
        self.upsert_profile(
            user=player_user,
            role='Player',
            team_name='Varsity A',
            linked_player=maya_haddad,
            bio='Setter on Varsity A.',
        )

        parent_user = self.upsert_user(
            username='parent.hala.haddad@volleymasters.test',
            email='parent.hala.haddad@volleymasters.test',
            first_name='Hala',
            last_name='Haddad',
            password=DEMO_PASSWORD,
            is_staff=False,
            is_superuser=False,
        )
        self.upsert_profile(
            user=parent_user,
            role='Parent',
            team_name='Varsity A',
            linked_player=maya_haddad,
            bio='Parent contact for Maya Haddad.',
        )

        self.stdout.write(self.style.SUCCESS('Demo users are ready.'))
        self.stdout.write('  Admin: demo.admin@volleymasters.test / DemoPass123!')
        self.stdout.write('  Coach: coach.varsitya.1@volleymasters.test / DemoPass123!')
        self.stdout.write('  Player: player.varsitya.1@volleymasters.test / DemoPass123!')
        self.stdout.write('  Parent: parent.hala.haddad@volleymasters.test / DemoPass123!')

    def ensure_team(self, name, description):
        team, _ = Team.objects.update_or_create(
            name=name,
            defaults={
                'description': description,
                'is_archived': False,
            },
        )
        return team

    def ensure_player(self, name, team_name, position, jersey_number):
        player, _ = VoleyPlayer.objects.update_or_create(
            name=name,
            defaults={
                'dateJoined': date(2025, 9, 1),
                'position': position,
                'jersey_number': jersey_number,
                'team_name': team_name,
                'status': 'Active',
                'salary': Decimal('0.00'),
                'contactPerson': f'{team_name} Staff',
            },
        )
        return player

    def upsert_user(self, username, email, first_name, last_name, password, is_staff, is_superuser):
        user, _ = User.objects.get_or_create(username=username)
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        user.is_staff = is_staff
        user.is_superuser = is_superuser
        user.is_active = True
        user.set_password(password)
        user.save()
        return user

    def upsert_profile(self, user, role, team_name, linked_player, bio=''):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.role = role
        profile.team_name = team_name
        profile.linked_player = linked_player
        if bio:
            profile.bio = bio
        profile.save()
        return profile
