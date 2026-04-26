from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import EmailAuthenticationForm, GameForm, PracticeBookingForm
from .models import AdminActivityLog, Announcement, AnnouncementRead, AttendanceRecord, AttendanceSession, ChatMessage, ChatThread, Game, GameLineup, MatchStatistics, Notification, Payment, PracticeBooking, SmartTrainPlan, UserProfile, VoleyPlayer
from .views import build_game_lineup


class LoginTests(TestCase):
    def setUp(self):
        User.objects.create_user(
            username='user',
            email='test@gmail.com',
            password='SecurePass123',
            is_staff=True,
        )

    def test_user_can_login_with_username(self):
        response = self.client.post(reverse('login'), {
            'username': 'user',
            'password': 'SecurePass123',
        })

        self.assertRedirects(response, reverse('home'))

    def test_user_can_login_with_email(self):
        response = self.client.post(reverse('login'), {
            'username': 'test@gmail.com',
            'password': 'SecurePass123',
        })

        self.assertRedirects(response, reverse('home'))

    def test_login_respects_next_parameter(self):
        response = self.client.post(
            reverse('login') + f"?next={reverse('booking')}",
            {
                'username': 'user',
                'password': 'SecurePass123',
                'next': reverse('booking'),
            },
        )

        self.assertRedirects(response, reverse('booking'))

    def test_inactive_user_gets_clear_deactivation_message_with_username(self):
        user = User.objects.get(username='user')
        user.is_active = False
        user.save(update_fields=['is_active'])

        response = self.client.post(reverse('login'), {
            'username': 'user',
            'password': 'SecurePass123',
        })

        self.assertContains(response, EmailAuthenticationForm.INACTIVE_ACCOUNT_ERROR)

    def test_inactive_user_gets_clear_deactivation_message_with_email(self):
        user = User.objects.get(username='user')
        user.is_active = False
        user.save(update_fields=['is_active'])

        response = self.client.post(reverse('login'), {
            'username': 'test@gmail.com',
            'password': 'SecurePass123',
        })

        self.assertContains(response, EmailAuthenticationForm.INACTIVE_ACCOUNT_ERROR)

    def test_inactive_user_with_existing_session_is_logged_out_from_protected_page(self):
        user = User.objects.get(username='user')
        self.client.login(username='user', password='SecurePass123')
        user.is_active = False
        user.save(update_fields=['is_active'])

        response = self.client.get(reverse('dashboard'))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")


class PendingApprovalFlowTests(TestCase):
    def test_signup_creates_pending_profile_and_redirects_to_waiting_page(self):
        response = self.client.post(reverse('signup'), {
            'full_name': 'Pending User',
            'email': 'pending@example.com',
            'password1': 'SecurePass123',
            'password2': 'SecurePass123',
        })

        self.assertRedirects(response, reverse('pending_approval'))
        user = User.objects.get(username='pending@example.com')
        self.assertEqual(user.profile.role, 'Pending')

    def test_pending_user_login_redirects_to_pending_approval(self):
        user = User.objects.create_user(
            username='pending@example.com',
            email='pending@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=user, role='Pending')

        response = self.client.post(reverse('login'), {
            'username': 'pending@example.com',
            'password': 'SecurePass123',
        })

        self.assertRedirects(response, reverse('pending_approval'))

    def test_pending_user_is_redirected_away_from_dashboard(self):
        user = User.objects.create_user(
            username='pending@example.com',
            email='pending@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=user, role='Pending')
        self.client.login(username='pending@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertRedirects(response, reverse('pending_approval'))

    def test_pending_approval_page_shows_waiting_message(self):
        user = User.objects.create_user(
            username='pending@example.com',
            email='pending@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=user, role='Pending')
        self.client.login(username='pending@example.com', password='SecurePass123')

        response = self.client.get(reverse('pending_approval'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your account has been created and is waiting for admin approval.')
        self.assertContains(response, 'Once an admin assigns your role, you will be able to access the platform.')

    def test_admin_can_assign_pending_user_role_and_user_can_access_platform(self):
        pending_user = User.objects.create_user(
            username='pending@example.com',
            email='pending@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=pending_user, role='Pending')
        admin_user = User.objects.create_user(
            username='admin@example.com',
            email='admin@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        UserProfile.objects.create(user=admin_user, role='Admin')
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_user_role', args=[pending_user.id]), {
            'role': 'Player',
            'linked_player': '',
            'team_name': '',
        })

        self.assertRedirects(response, reverse('admin_panel'))
        pending_user.refresh_from_db()
        self.assertEqual(pending_user.profile.role, 'Player')

        self.client.logout()
        self.client.login(username='pending@example.com', password='SecurePass123')
        dashboard_response = self.client.get(reverse('dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)


class PracticeBookingConflictTests(TestCase):
    def setUp(self):
        upcoming_match_date = timezone.localdate() + timedelta(days=3)
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=date(2026, 4, 15),
            start_time=time(16, 0),
            end_time=time(18, 0),
            purpose='Team practice',
        )

    def make_form(self, **overrides):
        data = {
            'team_name': 'JV Team',
            'court': 'Court 1',
            'date': '2026-04-15',
            'start_time': '17:00',
            'end_time': '19:00',
            'purpose': 'Serve receive',
        }
        data.update(overrides)
        return PracticeBookingForm(data=data)

    def test_overlapping_booking_on_same_court_is_rejected(self):
        form = self.make_form()

        self.assertFalse(form.is_valid())
        self.assertIn(PracticeBookingForm.CONFLICT_ERROR, form.non_field_errors())

    def test_exact_same_booking_time_is_rejected(self):
        form = self.make_form(start_time='16:00', end_time='18:00')

        self.assertFalse(form.is_valid())
        self.assertIn(PracticeBookingForm.CONFLICT_ERROR, form.non_field_errors())

    def test_back_to_back_booking_on_same_court_is_allowed(self):
        form = self.make_form(start_time='18:00', end_time='19:00')

        self.assertTrue(form.is_valid())

    def test_overlapping_booking_on_different_court_is_allowed(self):
        form = self.make_form(court='Court 2')

        self.assertTrue(form.is_valid())

    def test_end_time_must_be_after_start_time(self):
        form = self.make_form(start_time='18:00', end_time='18:00')

        self.assertFalse(form.is_valid())
        self.assertIn('End time must be after start time.', form.non_field_errors())


class GameEditingTests(TestCase):
    def setUp(self):
        upcoming_match_date = timezone.localdate() + timedelta(days=3)
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        self.other_coach = User.objects.create_user(
            username='othercoach@example.com',
            email='othercoach@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.other_coach, role='Coach')

        self.game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Beirut Falcons',
            court='Court 1',
            match_date=upcoming_match_date,
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
            notes='Initial details',
        )

    def test_coach_can_edit_own_game_details(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('edit_game', args=[self.game.id]), {
            'team_name': 'Varsity A',
            'opponent': 'Cedars Club',
            'court': 'Court 2',
            'match_date': '2026-04-22',
            'start_time': '19:00',
            'end_time': '21:00',
            'status': 'Cancelled',
            'notes': 'Updated match details',
        })

        self.assertRedirects(response, reverse('dashboard'))
        self.game.refresh_from_db()
        self.assertEqual(self.game.opponent, 'Cedars Club')
        self.assertEqual(self.game.court, 'Court 2')
        self.assertEqual(str(self.game.match_date), '2026-04-22')
        self.assertEqual(str(self.game.start_time), '19:00:00')
        self.assertEqual(self.game.status, 'Cancelled')
        self.assertEqual(self.game.notes, 'Updated match details')

    def test_coach_cannot_edit_another_coachs_game(self):
        self.client.login(username='othercoach@example.com', password='SecurePass123')

        response = self.client.post(reverse('edit_game', args=[self.game.id]), {
            'team_name': 'Varsity A',
            'opponent': 'Changed Opponent',
            'court': 'Court 3',
            'match_date': '2026-04-23',
            'start_time': '17:00',
            'end_time': '19:00',
            'status': 'Scheduled',
            'notes': 'This should not save',
        })

        self.assertEqual(response.status_code, 404)
        self.game.refresh_from_db()
        self.assertEqual(self.game.opponent, 'Beirut Falcons')

    def test_edit_game_requires_coach_role(self):
        player = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=player, role='Player')
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('edit_game', args=[self.game.id]))

        self.assertEqual(response.status_code, 403)

    def test_non_owner_coach_does_not_see_manage_buttons(self):
        self.client.login(username='othercoach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertNotContains(response, reverse('edit_game', args=[self.game.id]))
        self.assertNotContains(response, reverse('cancel_game', args=[self.game.id]))
        self.assertNotContains(response, reverse('delete_game', args=[self.game.id]))

    def test_admin_can_manage_any_game(self):
        admin = User.objects.create_user(
            username='admin@example.com',
            email='admin@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        UserProfile.objects.create(user=admin, role='Admin')
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, reverse('edit_game', args=[self.game.id]))

    def test_coach_can_edit_match_statistics(self):
        player = VoleyPlayer.objects.create(
            name='Omar Raad',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='5',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach A',
        )
        lineup_entry = GameLineup.objects.create(
            game=self.game,
            player=player,
            assigned_position='Setter',
            jersey_snapshot='5',
            display_order=1,
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('game_lineup', args=[self.game.id]), {
            f'match_aces_{lineup_entry.id}': '2',
            f'match_blocks_{lineup_entry.id}': '3',
            f'match_kills_{lineup_entry.id}': '7',
            f'match_receptions_{lineup_entry.id}': '5',
            f'match_digs_{lineup_entry.id}': '4',
            f'match_service_aces_{lineup_entry.id}': '1',
        })

        self.assertRedirects(response, reverse('game_lineup', args=[self.game.id]))
        lineup_entry.refresh_from_db()
        self.assertEqual(lineup_entry.match_aces, 2)
        self.assertEqual(lineup_entry.match_blocks, 3)
        self.assertEqual(lineup_entry.match_kills, 7)
        self.assertEqual(lineup_entry.match_receptions, 5)
        self.assertEqual(lineup_entry.match_digs, 4)
        self.assertEqual(lineup_entry.match_service_aces, 1)

    def test_other_coach_cannot_edit_match_statistics(self):
        player = VoleyPlayer.objects.create(
            name='Mia Saleh',
            dateJoined=date(2026, 1, 11),
            position='Libero',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach B',
        )
        lineup_entry = GameLineup.objects.create(
            game=self.game,
            player=player,
            assigned_position='Libero',
            jersey_snapshot='9',
            display_order=1,
        )
        self.client.login(username='othercoach@example.com', password='SecurePass123')

        response = self.client.post(reverse('game_lineup', args=[self.game.id]), {
            f'match_aces_{lineup_entry.id}': '9',
        })

        self.assertEqual(response.status_code, 403)
        lineup_entry.refresh_from_db()
        self.assertEqual(lineup_entry.match_aces, 0)

    def test_coach_can_clear_match_statistics(self):
        player = VoleyPlayer.objects.create(
            name='Nadine Raad',
            dateJoined=date(2026, 1, 15),
            position='Outside Hitter',
            jersey_number='13',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach C',
        )
        lineup_entry = GameLineup.objects.create(
            game=self.game,
            player=player,
            assigned_position='Outside Hitter',
            jersey_snapshot='13',
            display_order=1,
            match_aces=4,
            match_blocks=3,
            match_kills=8,
            match_receptions=5,
            match_digs=6,
            match_service_aces=2,
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('game_lineup', args=[self.game.id]), {
            'action': 'clear_stats',
        })

        self.assertRedirects(response, reverse('game_lineup', args=[self.game.id]))
        lineup_entry.refresh_from_db()
        self.assertEqual(lineup_entry.match_aces, 0)
        self.assertEqual(lineup_entry.match_blocks, 0)
        self.assertEqual(lineup_entry.match_kills, 0)
        self.assertEqual(lineup_entry.match_receptions, 0)
        self.assertEqual(lineup_entry.match_digs, 0)
        self.assertEqual(lineup_entry.match_service_aces, 0)

    def test_other_coach_cannot_clear_match_statistics(self):
        player = VoleyPlayer.objects.create(
            name='Lea Fares',
            dateJoined=date(2026, 1, 16),
            position='Middle Blocker',
            jersey_number='15',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach D',
        )
        lineup_entry = GameLineup.objects.create(
            game=self.game,
            player=player,
            assigned_position='Middle Blocker',
            jersey_snapshot='15',
            display_order=1,
            match_aces=1,
            match_blocks=4,
            match_kills=5,
            match_receptions=2,
            match_digs=3,
            match_service_aces=1,
        )
        self.client.login(username='othercoach@example.com', password='SecurePass123')

        response = self.client.post(reverse('game_lineup', args=[self.game.id]), {
            'action': 'clear_stats',
        })

        self.assertEqual(response.status_code, 403)
        lineup_entry.refresh_from_db()
        self.assertEqual(lineup_entry.match_aces, 1)
        self.assertEqual(lineup_entry.match_blocks, 4)
        self.assertEqual(lineup_entry.match_kills, 5)
        self.assertEqual(lineup_entry.match_receptions, 2)
        self.assertEqual(lineup_entry.match_digs, 3)
        self.assertEqual(lineup_entry.match_service_aces, 1)


class PlayerEditingFlowTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coachroster@example.com',
            email='coachroster@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        self.player = VoleyPlayer.objects.create(
            name='Lynn Saab',
            dateJoined=date(2026, 1, 12),
            position='Libero',
            jersey_number='11',
            team_name='Varsity A',
            status='Active',
            salary='0.00',
            contactPerson='Parent B',
            total_aces=3,
            total_blocks=2,
            serve_percentage='80.00',
            win_rate='60.00',
            total_kills=10,
            total_receptions=12,
            total_digs=14,
            service_aces=1,
        )

    def test_coach_can_update_roster_fields_and_return_to_roster(self):
        self.client.login(username='coachroster@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_player', args=[self.player.id]), {
            'name': 'Lynn Saab',
            'dateJoined': '2026-01-12',
            'position': 'Libero',
            'jersey_number': '99',
            'team_name': 'JV Team',
            'status': 'Active',
            'salary': '0.00',
            'contactPerson': 'Updated Contact',
        })

        self.assertRedirects(response, reverse('players_roster'))
        self.player.refresh_from_db()
        self.assertEqual(self.player.jersey_number, '99')
        self.assertEqual(self.player.team_name, 'JV Team')
        self.assertEqual(self.player.contactPerson, 'Updated Contact')
        self.assertEqual(self.player.total_aces, 3)
        self.assertEqual(self.player.total_digs, 14)

    def test_coach_cannot_save_duplicate_jersey_number_for_same_team(self):
        VoleyPlayer.objects.create(
            name='Maya Haddad',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='32',
            team_name='Varsity A',
            status='Active',
            salary='0.00',
            contactPerson='Parent A',
        )
        self.client.login(username='coachroster@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_player', args=[self.player.id]), {
            'name': 'Lynn Saab',
            'dateJoined': '2026-01-12',
            'position': 'Libero',
            'jersey_number': '32',
            'team_name': 'Varsity A',
            'status': 'Active',
            'salary': '0.00',
            'contactPerson': 'Parent B',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already taken for that team')
        self.player.refresh_from_db()
        self.assertEqual(self.player.jersey_number, '11')


class ParentRosterTests(TestCase):
    def setUp(self):
        self.parent_user = User.objects.create_user(
            username='parent@example.com',
            email='parent@example.com',
            password='SecurePass123',
        )
        self.parent_profile = UserProfile.objects.create(user=self.parent_user, role='Parent')
        self.linked_player = VoleyPlayer.objects.create(
            name='Maya Haddad',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='7',
            team_name='Varsity A',
            status='Active',
            salary='0.00',
            contactPerson='Parent A',
        )
        self.teammate = VoleyPlayer.objects.create(
            name='Lynn Saab',
            dateJoined=date(2026, 1, 12),
            position='Libero',
            jersey_number='11',
            team_name='Varsity A',
            status='Active',
            salary='0.00',
            contactPerson='Parent B',
        )
        self.other_team_player = VoleyPlayer.objects.create(
            name='Nour Farah',
            dateJoined=date(2026, 1, 14),
            position='Middle Blocker',
            jersey_number='4',
            team_name='JV Team',
            status='Active',
            salary='0.00',
            contactPerson='Parent C',
        )
        self.parent_profile.linked_player = self.linked_player
        self.parent_profile.team_name = self.linked_player.team_name
        self.parent_profile.save(update_fields=['linked_player', 'team_name'])

    def test_parent_can_view_only_child_team_roster(self):
        self.client.login(username='parent@example.com', password='SecurePass123')

        response = self.client.get(reverse('players_roster'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Varsity A Roster')
        self.assertContains(response, self.linked_player.name)
        self.assertContains(response, self.teammate.name)
        self.assertNotContains(response, self.other_team_player.name)

    def test_parent_only_gets_stats_link_for_linked_child(self):
        self.client.login(username='parent@example.com', password='SecurePass123')

        response = self.client.get(reverse('players_roster'))

        self.assertNotContains(response, reverse('player_stats', args=[self.linked_player.id]))
        self.assertNotContains(response, reverse('player_stats', args=[self.teammate.id]))
        self.assertNotContains(response, 'View Child Stats')
        self.assertNotContains(response, 'View Stats')
        self.assertNotContains(response, 'Update Stats')
        self.assertNotContains(response, reverse('update_player', args=[self.linked_player.id]))
        self.assertNotContains(response, reverse('delete_player', args=[self.linked_player.id]))

    def test_parent_without_linked_child_sees_empty_roster_state(self):
        self.parent_profile.linked_player = None
        self.parent_profile.team_name = ''
        self.parent_profile.save(update_fields=['linked_player', 'team_name'])
        self.client.login(username='parent@example.com', password='SecurePass123')

        response = self.client.get(reverse('players_roster'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No linked child found yet.')

    def test_roster_attaches_linked_profile_to_matching_player(self):
        teammate_user = User.objects.create_user(
            username='teammateprofile@example.com',
            email='teammateprofile@example.com',
            password='SecurePass123',
        )
        teammate_profile = UserProfile.objects.create(
            user=teammate_user,
            role='Player',
            linked_player=self.teammate,
        )
        self.client.login(username='parent@example.com', password='SecurePass123')

        response = self.client.get(reverse('players_roster'))

        players = list(response.context['players'])
        teammate = next(player for player in players if player.id == self.teammate.id)
        self.assertEqual(teammate.linked_profile, teammate_profile)
        self.assertEqual(teammate.avatar_initials, 'LS')


class ParentPaymentsTests(TestCase):
    def setUp(self):
        self.parent_user = User.objects.create_user(
            username='parentpay@example.com',
            email='parentpay@example.com',
            password='SecurePass123',
        )
        self.parent_profile = UserProfile.objects.create(user=self.parent_user, role='Parent')
        self.linked_player = VoleyPlayer.objects.create(
            name='Nadine Khoury',
            dateJoined=date(2026, 2, 1),
            position='Setter',
            jersey_number='14',
            team_name='Under 18',
            status='Active',
            salary='0.00',
            contactPerson='Parent K',
        )
        self.parent_profile.linked_player = self.linked_player
        self.parent_profile.team_name = self.linked_player.team_name
        self.parent_profile.save(update_fields=['linked_player', 'team_name'])

    def test_parent_with_linked_player_can_view_payments_page(self):
        self.client.login(username='parentpay@example.com', password='SecurePass123')

        response = self.client.get(reverse('payments'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Payments')
        self.assertContains(response, self.linked_player.name)
        self.assertContains(response, 'Pay Now')

    def test_parent_page_auto_creates_current_month_payment(self):
        self.client.login(username='parentpay@example.com', password='SecurePass123')

        self.client.get(reverse('payments'))

        current_month = timezone.localdate().strftime('%B %Y')
        payment = Payment.objects.get(player=self.linked_player, month=current_month)
        self.assertEqual(payment.amount, Decimal('150.00'))
        self.assertFalse(payment.is_paid)

    def test_parent_can_mark_payment_paid_with_selected_method(self):
        current_month = timezone.localdate().strftime('%B %Y')
        payment = Payment.objects.create(
            player=self.linked_player,
            month=current_month,
            amount=Decimal('150.00'),
            due_date=timezone.localdate() + timedelta(days=7),
        )
        self.client.login(username='parentpay@example.com', password='SecurePass123')

        response = self.client.post(reverse('payments'), {
            'payment_id': payment.id,
            'payment_method': 'card',
        })

        self.assertRedirects(response, reverse('payments'))
        payment.refresh_from_db()
        self.assertTrue(payment.is_paid)
        self.assertEqual(payment.payment_method, 'card')
        self.assertIsNotNone(payment.paid_at)

    def test_non_parent_cannot_access_payments_page(self):
        coach = User.objects.create_user(
            username='coachpay@example.com',
            email='coachpay@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=coach, role='Coach')
        self.client.login(username='coachpay@example.com', password='SecurePass123')

        response = self.client.get(reverse('payments'))

        self.assertEqual(response.status_code, 403)

    def test_parent_without_linked_player_cannot_access_payments_page(self):
        self.parent_profile.linked_player = None
        self.parent_profile.team_name = ''
        self.parent_profile.save(update_fields=['linked_player', 'team_name'])
        self.client.login(username='parentpay@example.com', password='SecurePass123')

        response = self.client.get(reverse('payments'))

        self.assertEqual(response.status_code, 403)


class AdminPaymentsTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            username='adminpay@example.com',
            email='adminpay@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin_user, role='Admin')
        self.player_one = VoleyPlayer.objects.create(
            name='Lia Tohme',
            dateJoined=date(2026, 2, 5),
            position='Libero',
            jersey_number='3',
            team_name='Varsity A',
            status='Active',
            salary='0.00',
            contactPerson='Parent L',
        )
        self.player_two = VoleyPlayer.objects.create(
            name='Rana Khater',
            dateJoined=date(2026, 2, 7),
            position='Setter',
            jersey_number='9',
            team_name='JV Team',
            status='Active',
            salary='0.00',
            contactPerson='Parent R',
        )
        self.unpaid_payment = Payment.objects.create(
            player=self.player_one,
            month='May 2026',
            amount=Decimal('150.00'),
            due_date=date(2026, 5, 31),
        )
        self.paid_payment = Payment.objects.create(
            player=self.player_two,
            month='May 2026',
            amount=Decimal('165.00'),
            due_date=date(2026, 5, 31),
            is_paid=True,
            payment_method='card',
            paid_at=timezone.now(),
        )

    def test_admin_can_view_all_payments_table(self):
        self.client.login(username='adminpay@example.com', password='SecurePass123')

        response = self.client.get(reverse('payments'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Payments Dashboard')
        self.assertContains(response, self.player_one.name)
        self.assertContains(response, self.player_two.name)
        self.assertContains(response, 'Mark as Paid')

    def test_admin_can_filter_payments_by_team(self):
        self.client.login(username='adminpay@example.com', password='SecurePass123')

        response = self.client.get(reverse('payments'), {'team_name': 'Varsity A'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.player_one.name)
        self.assertNotContains(response, self.player_two.name)

    def test_admin_can_mark_unpaid_payment_as_paid_from_table(self):
        self.client.login(username='adminpay@example.com', password='SecurePass123')

        response = self.client.post(reverse('payments'), {
            'action': 'admin_mark_paid',
            'payment_id': self.unpaid_payment.id,
            'team_name': 'Varsity A',
        })

        self.assertRedirects(response, f"{reverse('payments')}?team_name=Varsity A")
        self.unpaid_payment.refresh_from_db()
        self.assertTrue(self.unpaid_payment.is_paid)
        self.assertEqual(self.unpaid_payment.payment_method, 'desk')
        self.assertIsNotNone(self.unpaid_payment.paid_at)


class AnnouncementCreationTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
            first_name='Taylor',
            last_name='Coach',
        )
        self.other_coach = User.objects.create_user(
            username='other@example.com',
            email='other@example.com',
            password='SecurePass123',
        )
        self.player = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )

    def test_announcements_page_is_visible_without_login(self):
        response = self.client.get(reverse('announcements'))

        self.assertEqual(response.status_code, 200)

    def test_player_cannot_create_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Player')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('announcements'), {
            'title': 'Player Update',
            'category': 'General',
            'team_name': 'Varsity A',
            'message': 'This should be blocked.',
        })

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Announcement.objects.filter(title='Player Update').exists())

    def test_player_does_not_see_create_announcement_form(self):
        UserProfile.objects.create(user=self.coach, role='Player')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcements'))

        self.assertNotContains(response, 'Share Announcement')

    def test_logged_in_coach_can_create_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player, role='Player', team_name='Varsity A')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('announcements'), {
            'title': 'Extra Practice Session',
            'category': 'Practice',
            'team_name': 'Varsity A',
            'message': 'Practice starts at 6 PM on Court 1.',
        })

        self.assertRedirects(response, reverse('announcements'))
        announcement = Announcement.objects.get(title='Extra Practice Session')
        self.assertEqual(announcement.author, self.coach)
        self.assertEqual(announcement.message, 'Practice starts at 6 PM on Court 1.')
        notification = Notification.objects.get(user=self.player)
        self.assertEqual(notification.related_announcement, announcement)
        self.assertEqual(notification.title, 'Extra Practice Session')
        self.assertEqual(len(mail.outbox), 1)

    def test_announcement_notifies_linked_parent_for_matching_team(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        player_record = VoleyPlayer.objects.create(
            name='Linked Child',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='7',
            team_name='Varsity A',
            status='Active',
        )
        parent_user = User.objects.create_user(
            username='parentnotify@example.com',
            email='parentnotify@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=parent_user, role='Parent', linked_player=player_record)
        self.client.login(username='coach@example.com', password='SecurePass123')

        self.client.post(reverse('announcements'), {
            'title': 'Family Update',
            'category': 'Parents',
            'team_name': 'Varsity A',
            'message': 'Parents should see this update.',
        })

        self.assertTrue(Notification.objects.filter(user=parent_user, title='Family Update').exists())

    def test_announcement_requires_message(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('announcements'), {
            'title': 'Missing Message',
            'category': 'General',
            'team_name': 'JV Team',
            'message': '',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Announcement.objects.filter(title='Missing Message').exists())

    def test_edit_announcement_page_requires_login(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Practice Update',
            category='Practice',
            team_name='Varsity A',
            message='Practice is at 6 PM.',
        )

        response = self.client.get(reverse('edit_announcement', args=[announcement.id]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_logged_in_coach_can_edit_own_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Practice Update',
            category='Practice',
            team_name='Varsity A',
            message='Practice is at 6 PM.',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('edit_announcement', args=[announcement.id]), {
            'title': 'Practice Time Changed',
            'category': 'Practice',
            'team_name': 'Varsity A',
            'message': 'Practice now starts at 7 PM on Court 2.',
        })

        self.assertRedirects(response, reverse('announcements'))
        announcement.refresh_from_db()
        self.assertEqual(announcement.title, 'Practice Time Changed')
        self.assertEqual(announcement.message, 'Practice now starts at 7 PM on Court 2.')

    def test_coach_cannot_edit_another_coachs_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.other_coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Private Team Update',
            category='General',
            team_name='Varsity A',
            message='Original message.',
        )
        self.client.login(username='other@example.com', password='SecurePass123')

        response = self.client.post(reverse('edit_announcement', args=[announcement.id]), {
            'title': 'Changed by Other Coach',
            'category': 'General',
            'team_name': 'Varsity A',
            'message': 'This should not save.',
        })

        self.assertEqual(response.status_code, 404)
        announcement.refresh_from_db()
        self.assertEqual(announcement.title, 'Private Team Update')
        self.assertEqual(announcement.message, 'Original message.')

    def test_logged_in_coach_can_archive_own_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Outdated Update',
            category='General',
            team_name='Varsity A',
            message='This message is no longer current.',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('archive_announcement', args=[announcement.id]))

        self.assertRedirects(response, reverse('announcements'))
        announcement.refresh_from_db()
        self.assertTrue(announcement.is_archived)

    def test_archived_announcements_are_hidden_from_list(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        Announcement.objects.create(
            author=self.coach,
            title='Visible Update',
            category='General',
            team_name='Varsity A',
            message='This should be shown.',
        )
        Announcement.objects.create(
            author=self.coach,
            title='Archived Update',
            category='General',
            team_name='Varsity A',
            message='This should be hidden.',
            is_archived=True,
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcements'))

        self.assertContains(response, 'Visible Update')
        self.assertNotContains(response, 'Archived Update')

    def test_get_archive_url_does_not_archive_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Keep Visible',
            category='General',
            team_name='Varsity A',
            message='This should remain visible.',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('archive_announcement', args=[announcement.id]))

        self.assertRedirects(response, reverse('announcements'))
        announcement.refresh_from_db()
        self.assertFalse(announcement.is_archived)

    def test_coach_cannot_archive_another_coachs_announcement(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.other_coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Other Coach Update',
            category='General',
            team_name='Varsity A',
            message='Only the author can archive this.',
        )
        self.client.login(username='other@example.com', password='SecurePass123')

        response = self.client.post(reverse('archive_announcement', args=[announcement.id]))

        self.assertEqual(response.status_code, 404)
        announcement.refresh_from_db()
        self.assertFalse(announcement.is_archived)

    def test_logged_in_user_can_mark_announcement_as_read(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player, role='Player')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Read Me',
            category='General',
            team_name='Varsity A',
            message='Track that this announcement was viewed.',
        )
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.post(reverse('mark_announcement_read', args=[announcement.id]))

        self.assertRedirects(response, reverse('announcements'))
        self.assertTrue(
            AnnouncementRead.objects.filter(announcement=announcement, user=self.player).exists()
        )

    def test_mark_announcement_read_requires_login(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Protected Read',
            category='General',
            team_name='Varsity A',
            message='Login required to mark this as read.',
        )

        response = self.client.post(reverse('mark_announcement_read', args=[announcement.id]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])
        self.assertFalse(AnnouncementRead.objects.filter(announcement=announcement).exists())

    def test_announcements_page_shows_read_state_for_current_user(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player, role='Player')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Match Reminder',
            category='General',
            team_name='Varsity A',
            message='Please arrive 30 minutes early.',
        )
        AnnouncementRead.objects.create(announcement=announcement, user=self.player)
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcements'))

        self.assertContains(response, 'Read')
        self.assertContains(response, 'Viewed')
        self.assertNotContains(response, 'Mark as Read')

    def test_marking_announcement_as_read_is_idempotent(self):
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player, role='Player')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='Single Receipt',
            category='General',
            team_name='Varsity A',
            message='This should only create one read receipt.',
        )
        self.client.login(username='player@example.com', password='SecurePass123')

        self.client.post(reverse('mark_announcement_read', args=[announcement.id]))
        self.client.post(reverse('mark_announcement_read', args=[announcement.id]))

        self.assertEqual(
            AnnouncementRead.objects.filter(announcement=announcement, user=self.player).count(),
            1,
        )

    def test_team_news_link_shows_unread_announcement_count(self):
        UserProfile.objects.create(user=self.player, role='Player')
        Notification.objects.create(
            user=self.player,
            title='New Match Time',
            message='Your team match starts one hour earlier.',
            related_announcement=Announcement.objects.create(
                author=self.coach,
                title='New Match Time',
                category='General',
                team_name='Varsity A',
                message='Your team match starts one hour earlier.',
            ),
        )
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Team News (1)')

    def test_opening_announcements_marks_related_notifications_as_read(self):
        UserProfile.objects.create(user=self.player, role='Player')
        announcement = Announcement.objects.create(
            author=self.coach,
            title='New Match Time',
            category='General',
            team_name='Varsity A',
            message='Your team match starts one hour earlier.',
        )
        notification = Notification.objects.create(
            user=self.player,
            title='New Match Time',
            message='Your team match starts one hour earlier.',
            related_announcement=announcement,
        )
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcements'))

        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)
        self.assertContains(response, 'Team News')


class ChatFeatureTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coachchat@example.com',
            email='coachchat@example.com',
            password='SecurePass123',
            first_name='Casey',
            last_name='Coach',
        )
        self.player_user = User.objects.create_user(
            username='playerchat@example.com',
            email='playerchat@example.com',
            password='SecurePass123',
            first_name='Parker',
            last_name='Player',
        )
        self.teammate_user = User.objects.create_user(
            username='teammate@example.com',
            email='teammate@example.com',
            password='SecurePass123',
            first_name='Taylor',
            last_name='Teammate',
        )
        self.parent_user = User.objects.create_user(
            username='parentchat@example.com',
            email='parentchat@example.com',
            password='SecurePass123',
            first_name='Pat',
            last_name='Parent',
        )
        self.admin_user = User.objects.create_user(
            username='adminchat@example.com',
            email='adminchat@example.com',
            password='SecurePass123',
            is_staff=True,
            first_name='Alex',
            last_name='Admin',
        )
        self.other_player_user = User.objects.create_user(
            username='otherteam@example.com',
            email='otherteam@example.com',
            password='SecurePass123',
            first_name='Owen',
            last_name='Other',
        )

        self.player = VoleyPlayer.objects.create(
            name='Parker Player',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='8',
            team_name='Varsity A',
            status='Active',
        )
        self.teammate = VoleyPlayer.objects.create(
            name='Taylor Teammate',
            dateJoined=date(2026, 1, 10),
            position='Outside Hitter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
        )
        self.other_player = VoleyPlayer.objects.create(
            name='Owen Other',
            dateJoined=date(2026, 1, 10),
            position='Libero',
            jersey_number='4',
            team_name='Under 18',
            status='Active',
        )

        UserProfile.objects.create(user=self.coach, role='Coach', team_name='Varsity A')
        UserProfile.objects.create(user=self.player_user, role='Player', linked_player=self.player)
        UserProfile.objects.create(user=self.teammate_user, role='Player', linked_player=self.teammate)
        UserProfile.objects.create(user=self.parent_user, role='Parent', linked_player=self.player)
        UserProfile.objects.create(user=self.admin_user, role='Admin')
        UserProfile.objects.create(user=self.other_player_user, role='Player', linked_player=self.other_player)

        self.announcement = Announcement.objects.create(
            author=self.coach,
            title='Practice Reminder',
            category='Practice',
            team_name='Varsity A',
            message='Come ready for serve receive drills.',
        )

    def test_player_sees_team_chat_in_chat_list(self):
        self.client.login(username='playerchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('chat_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Varsity A')
        self.assertContains(response, 'Team Chat')

    def test_parent_gets_chat_page_without_team_group_chats(self):
        self.client.login(username='parentchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('chat_list'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Group Chats')
        self.assertContains(response, 'Direct Chats')
        self.assertContains(response, 'Casey Coach')

    def test_announcement_reply_creates_direct_chat_with_author(self):
        self.client.login(username='playerchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcement_reply_chat', args=[self.announcement.id]))

        thread = ChatThread.objects.get(thread_type='direct', related_announcement=self.announcement)
        self.assertRedirects(response, f"{reverse('chat_list')}?thread={thread.id}")
        self.assertTrue(thread.participants.filter(id=self.player_user.id).exists())
        self.assertTrue(thread.participants.filter(id=self.coach.id).exists())

    def test_parent_can_open_announcement_reply_chat_with_coach(self):
        self.client.login(username='parentchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcement_reply_chat', args=[self.announcement.id]))

        thread = ChatThread.objects.get(thread_type='direct', related_announcement=self.announcement)
        self.assertRedirects(response, f"{reverse('chat_list')}?thread={thread.id}")
        self.assertTrue(thread.participants.filter(id=self.parent_user.id).exists())
        self.assertTrue(thread.participants.filter(id=self.coach.id).exists())

    def test_parent_cannot_open_direct_chat_with_player_announcement_author(self):
        player_announcement = Announcement.objects.create(
            author=self.teammate_user,
            title='Player Note',
            category='General',
            team_name='Varsity A',
            message='Parents should not open a player direct chat.',
        )
        self.client.login(username='parentchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('announcement_reply_chat', args=[player_announcement.id]))

        self.assertEqual(response.status_code, 403)

    def test_parent_without_linked_player_sees_empty_state(self):
        parent_profile = UserProfile.objects.get(user=self.parent_user)
        parent_profile.linked_player = None
        parent_profile.save(update_fields=['linked_player'])
        self.client.login(username='parentchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('chat_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No player is linked to your account yet. Please contact an admin.')

    def test_parent_menu_shows_chat_link(self):
        self.client.login(username='parentchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, reverse('chat_list'))

    def test_user_can_send_message_in_accessible_direct_chat(self):
        thread = ChatThread.objects.create(title='Coach & Player', thread_type='direct')
        thread.participants.add(self.coach, self.player_user)
        self.client.login(username='playerchat@example.com', password='SecurePass123')

        response = self.client.post(f"{reverse('chat_list')}?thread={thread.id}", {
            'body': 'Can we review my rotations after practice?',
        })

        self.assertRedirects(response, f"{reverse('chat_list')}?thread={thread.id}")
        self.assertTrue(
            ChatMessage.objects.filter(thread=thread, sender=self.player_user, body__contains='review my rotations').exists()
        )

    def test_unrelated_user_cannot_access_direct_chat(self):
        thread = ChatThread.objects.create(title='Coach & Player', thread_type='direct')
        thread.participants.add(self.coach, self.player_user)
        self.client.login(username='otherteam@example.com', password='SecurePass123')

        response = self.client.get(reverse('chat_thread', args=[thread.id]))

        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_access_chat_page(self):
        thread = ChatThread.objects.create(title='Coach & Player', thread_type='direct')
        thread.participants.add(self.coach, self.player_user)
        self.client.login(username='adminchat@example.com', password='SecurePass123')

        response = self.client.get(reverse('chat_list'))

        self.assertEqual(response.status_code, 403)


class AdminUserDeactivationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='admin@example.com',
            email='admin@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )

    def test_admin_panel_requires_login(self):
        response = self.client.get(reverse('admin_panel'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_admin_panel_requires_staff_user(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('admin_panel'))

        self.assertEqual(response.status_code, 403)

    def test_staff_admin_can_deactivate_user(self):
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.post(reverse('deactivate_user', args=[self.coach.id]))

        self.assertRedirects(response, reverse('admin_panel'))
        self.coach.refresh_from_db()
        self.assertFalse(self.coach.is_active)
        self.assertTrue(
            AdminActivityLog.objects.filter(
                action='Deactivated user',
                target_label=self.coach.username,
            ).exists()
        )

    def test_inactive_user_cannot_login(self):
        self.coach.is_active = False
        self.coach.save(update_fields=['is_active'])

        logged_in = self.client.login(username='coach@example.com', password='SecurePass123')

        self.assertFalse(logged_in)

    def test_get_deactivate_url_does_not_deactivate_user(self):
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.get(reverse('deactivate_user', args=[self.coach.id]))

        self.assertRedirects(response, reverse('admin_panel'))
        self.coach.refresh_from_db()
        self.assertTrue(self.coach.is_active)

    def test_admin_cannot_deactivate_self(self):
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.post(reverse('deactivate_user', args=[self.admin.id]))

        self.assertRedirects(response, reverse('admin_panel'))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_panel_shows_activity_log_entries(self):
        AdminActivityLog.objects.create(
            admin_user=self.admin,
            action='Created team',
            target_type='Team',
            target_label='Varsity B',
            details='No description provided.',
        )
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.get(reverse('admin_panel'))

        self.assertContains(response, 'Admin Activity Log')
        self.assertContains(response, 'Created team')
        self.assertContains(response, 'Varsity B')

    def test_admin_role_update_creates_activity_log(self):
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_user_role', args=[self.coach.id]), {
            'role': 'Coach',
            'linked_player': '',
            'team_name': 'Varsity A',
        })

        self.assertRedirects(response, reverse('admin_panel'))
        self.assertTrue(
            AdminActivityLog.objects.filter(
                action='Updated user access',
                target_label=self.coach.username,
            ).exists()
        )

    def test_admin_creating_team_adds_activity_log_entry(self):
        self.client.login(username='admin@example.com', password='SecurePass123')

        response = self.client.post(reverse('admin_panel'), {
            'action': 'create_team',
            'team-name': 'Varsity B',
            'team-description': 'Second competitive squad',
        })

        self.assertRedirects(response, reverse('admin_panel'))
        self.assertTrue(
            AdminActivityLog.objects.filter(
                action='Created team',
                target_label='Varsity B',
            ).exists()
        )


class DashboardAndBookingAccessTests(TestCase):
    def setUp(self):
        self.player = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.player, role='Player')
        UserProfile.objects.create(user=self.coach, role='Coach')

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_dashboard_no_longer_shows_profile_summary_card(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'No bio added yet.')

    def test_player_cannot_create_booking(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.post(reverse('booking'), {
            'team_name': 'Varsity A',
            'court': 'Court 1',
            'date': '2026-04-15',
            'start_time': '17:00',
            'end_time': '19:00',
            'purpose': 'Serve receive',
        })

        self.assertEqual(response.status_code, 403)
        self.assertEqual(PracticeBooking.objects.count(), 0)

    def test_player_does_not_see_create_booking_form(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('booking'))

        self.assertNotContains(response, 'Create Booking')

    def test_coach_can_create_booking(self):
        self.client.login(username='coach@example.com', password='SecurePass123')
        booking_date = date(2026, 4, 15)
        booking_week_start = booking_date - timedelta(days=booking_date.weekday())

        response = self.client.post(reverse('booking'), {
            'team_name': 'Varsity A',
            'court': 'Court 1',
            'date': booking_date.isoformat(),
            'start_time': '17:00',
            'end_time': '19:00',
            'purpose': 'Serve receive',
        })

        self.assertRedirects(response, f"{reverse('booking')}?week_start={booking_week_start.isoformat()}")
        self.assertEqual(PracticeBooking.objects.count(), 1)

    def test_booking_page_shows_weekly_calendar_with_existing_booking_block(self):
        today = timezone.localdate()
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=today,
            start_time=time(16, 0),
            end_time=time(18, 0),
            purpose='Existing practice',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('booking'))

        self.assertContains(response, 'Week of')
        self.assertContains(response, 'Existing practice')
        self.assertContains(response, 'Main Court')

    def test_booking_page_displays_conflict_warning_message(self):
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=date(2026, 4, 15),
            start_time=time(16, 0),
            end_time=time(18, 0),
            purpose='Existing practice',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('booking'), {
            'team_name': 'Varsity A',
            'court': 'Court 1',
            'date': '2026-04-15',
            'start_time': '17:00',
            'end_time': '19:00',
            'purpose': 'Conflicting practice',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Booking conflict detected.')
        self.assertContains(
            response,
            'That time slot is already booked. Choose a different court or adjust the session time.',
        )
        self.assertFalse(PracticeBooking.objects.filter(purpose='Conflicting practice').exists())

    def test_booking_recommendation_prefills_form(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('booking'), {
            'team_name': 'Varsity A',
            'court': 'Court 2',
            'date': '2026-04-20',
            'start_time': '18:00',
            'end_time': '20:00',
            'purpose': 'Team practice',
        })

        self.assertContains(response, 'value="2026-04-20"')
        self.assertContains(response, 'value="18:00"')
        self.assertContains(response, 'value="20:00"')
        self.assertContains(response, 'Court 2')

    def test_coach_can_create_game_record_from_dashboard(self):
        self.client.login(username='coach@example.com', password='SecurePass123')
        target_date = timezone.localdate() + timedelta(days=1)

        response = self.client.post(reverse('dashboard'), {
            'action': 'create_game',
            'team_name': 'Varsity A',
            'opponent': 'Byblos Waves',
            'court': 'Court 1',
            'match_date': target_date.isoformat(),
            'start_time': '18:00',
            'end_time': '20:00',
            'status': 'Scheduled',
            'notes': 'Regional league match',
        })

        self.assertRedirects(response, reverse('dashboard'))
        game = Game.objects.get(opponent='Byblos Waves')
        self.assertEqual(game.coach, self.coach)
        self.assertEqual(game.team_name, 'Varsity A')

    def test_dashboard_shows_slot_availability_with_hover_details(self):
        target_date = timezone.localdate() + timedelta(days=1)
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=target_date,
            start_time=time(17, 0),
            end_time=time(19, 0),
            purpose='Existing practice',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, 'Weekly Court Availability')
        self.assertContains(response, 'Available courts:')
        self.assertContains(response, 'Existing practice')

    def test_dashboard_rejects_court_slot_that_is_already_reserved(self):
        target_date = timezone.localdate() + timedelta(days=1)
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=target_date,
            start_time=time(17, 0),
            end_time=time(19, 0),
            purpose='Existing practice',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('dashboard'), {
            'action': 'create_game',
            'team_name': 'Varsity A',
            'opponent': 'Cedars Club',
            'court': 'Court 1',
            'match_date': target_date.isoformat(),
            'start_time': '17:00',
            'end_time': '19:00',
            'status': 'Scheduled',
            'notes': 'This should conflict',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, GameForm.COURT_CONFLICT_ERROR)
        self.assertFalse(Game.objects.filter(opponent='Cedars Club').exists())

    def test_dashboard_only_shows_upcoming_games(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        tomorrow = timezone.localdate() + timedelta(days=1)
        Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Yesterday Club',
            court='Court 1',
            match_date=yesterday,
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Tomorrow Club',
            court='Court 2',
            match_date=tomorrow,
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, 'Tomorrow Club')
        self.assertNotContains(response, 'Yesterday Club')

    def test_player_only_sees_games_for_linked_team(self):
        upcoming_date = timezone.localdate() + timedelta(days=1)
        linked_player = VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
        )
        player_profile = UserProfile.objects.get(user=self.player)
        player_profile.linked_player = linked_player
        player_profile.save(update_fields=['linked_player'])
        Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Visible Team',
            court='Court 1',
            match_date=upcoming_date,
            start_time=time(17, 0),
            end_time=time(19, 0),
            status='Scheduled',
        )
        Game.objects.create(
            coach=self.coach,
            team_name='JV Team',
            opponent='Hidden Team',
            court='Court 2',
            match_date=upcoming_date,
            start_time=time(19, 0),
            end_time=time(21, 0),
            status='Scheduled',
        )
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, 'Visible Team')
        self.assertNotContains(response, 'Hidden Team')

    def test_player_view_lineup_link_points_to_court_visualization(self):
        upcoming_date = timezone.localdate() + timedelta(days=1)
        linked_player = VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
        )
        player_profile = UserProfile.objects.get(user=self.player)
        player_profile.linked_player = linked_player
        player_profile.save(update_fields=['linked_player'])
        game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Visible Team',
            court='Court 1',
            match_date=upcoming_date,
            start_time=time(17, 0),
            end_time=time(19, 0),
            status='Scheduled',
        )
        build_game_lineup(game)
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, f'{reverse("court_visualization")}?game={game.id}')

    def test_player_menu_hides_court_visualization_link(self):
        linked_player = VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
        )
        player_profile = UserProfile.objects.get(user=self.player)
        player_profile.linked_player = linked_player
        player_profile.save(update_fields=['linked_player'])
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertNotContains(response, reverse('court_visualization'))

    def test_player_is_redirected_from_game_lineup_to_court_visualization(self):
        upcoming_date = timezone.localdate() + timedelta(days=1)
        linked_player = VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
        )
        player_profile = UserProfile.objects.get(user=self.player)
        player_profile.linked_player = linked_player
        player_profile.save(update_fields=['linked_player'])
        game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Visible Team',
            court='Court 1',
            match_date=upcoming_date,
            start_time=time(17, 0),
            end_time=time(19, 0),
            status='Scheduled',
        )
        build_game_lineup(game)
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('game_lineup', args=[game.id]))

        self.assertRedirects(response, f'{reverse("court_visualization")}?game={game.id}')

    def test_coach_sees_aggregated_team_statistics(self):
        VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
            total_aces=10,
            total_blocks=4,
            serve_percentage='80.00',
            win_rate='60.00',
            total_kills=15,
            total_receptions=20,
            total_digs=18,
            service_aces=5,
        )
        VoleyPlayer.objects.create(
            name='Rami Tarek',
            dateJoined=date(2026, 1, 8),
            position='Middle Blocker',
            jersey_number='12',
            team_name='Varsity A',
            status='Injured',
            salary='950.00',
            contactPerson='Coach',
            total_aces=6,
            total_blocks=8,
            serve_percentage='70.00',
            win_rate='50.00',
            total_kills=12,
            total_receptions=9,
            total_digs=7,
            service_aces=2,
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard') + '?team=Varsity%20A')

        self.assertContains(response, 'Team Trends')
        self.assertContains(response, 'Varsity A')
        self.assertContains(response, '2')
        self.assertContains(response, '1')
        self.assertContains(response, '75.0%')
        self.assertContains(response, '55.0%')
        self.assertContains(response, '16')
        self.assertContains(response, '12')
        self.assertContains(response, '27')
        self.assertContains(response, '25')

    def test_player_does_not_see_aggregated_team_statistics(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'))

        self.assertNotContains(response, 'Team Trends')

    def test_admin_dashboard_shows_update_stats_button_for_selected_player(self):
        admin_user = User.objects.create_user(
            username='admindashboard@example.com',
            email='admindashboard@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        UserProfile.objects.create(user=admin_user, role='Admin')
        player = VoleyPlayer.objects.create(
            name='Aya Rahal',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='21',
            team_name='JV Team',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
        )
        self.client.login(username='admindashboard@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard'), {
            'team': 'all',
            'player': str(player.id),
        })

        self.assertContains(response, 'Current Player Statistics')
        self.assertContains(response, reverse('update_player_statistics', args=[player.id]))

    def test_coach_can_export_statistics_report_as_csv(self):
        VoleyPlayer.objects.create(
            name='Lina Haddad',
            dateJoined=date(2026, 1, 5),
            position='Setter',
            jersey_number='9',
            team_name='Varsity A',
            status='Active',
            salary='900.00',
            contactPerson='Coach',
            total_aces=10,
            total_blocks=4,
            serve_percentage='80.00',
            win_rate='60.00',
            total_kills=15,
            total_receptions=20,
            total_digs=18,
            service_aces=5,
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('export_statistics') + '?team=Varsity%20A')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertIn('.csv"', response['Content-Disposition'])
        csv_text = response.content.decode('utf-8')
        self.assertIn('Team Statistics Report', csv_text)
        self.assertIn('Varsity A', csv_text)
        self.assertIn('Lina Haddad', csv_text)

    def test_player_cannot_export_statistics_report(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('export_statistics'))

        self.assertEqual(response.status_code, 403)

    def test_dashboard_hides_workload_watch(self):
        today = timezone.localdate()
        monitored_player = VoleyPlayer.objects.create(
            name='Rami Tarek',
            dateJoined=date(2026, 1, 8),
            position='Middle Blocker',
            jersey_number='12',
            team_name='Varsity A',
            status='Injured',
            salary='950.00',
            contactPerson='Coach',
            total_aces=6,
            total_blocks=8,
            serve_percentage='70.00',
            win_rate='50.00',
            total_kills=12,
            total_receptions=9,
            total_digs=7,
            service_aces=2,
        )
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=today,
            start_time=time(16, 0),
            end_time=time(18, 0),
            purpose='Heavy practice',
        )
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Intense Session',
            session_date=today,
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=monitored_player, status='Late')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('dashboard') + '?team=Varsity%20A')

        self.assertNotContains(response, 'Workload Watch')
        self.assertNotContains(response, 'Heavy Load')


class PasswordResetFlowTests(TestCase):
    def setUp(self):
        User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )

    def test_login_page_links_to_password_reset(self):
        response = self.client.get(reverse('login'))

        self.assertContains(response, reverse('password_reset'))

    def test_password_reset_request_sends_email(self):
        response = self.client.post(reverse('password_reset'), {
            'email': 'coach@example.com',
        })

        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('reset', mail.outbox[0].body.lower())


class AttendanceTrackingTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        self.player_user = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player_user, role='Player')
        self.player_one = VoleyPlayer.objects.create(
            name='Ali Hassan',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='7',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach A',
        )
        self.player_two = VoleyPlayer.objects.create(
            name='Maya Nader',
            dateJoined=date(2026, 1, 12),
            position='Libero',
            jersey_number='3',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach B',
        )

    def test_attendance_page_requires_login(self):
        response = self.client.get(reverse('attendance'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_coach_can_create_attendance_session(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('attendance'), {
            'action': 'create_session',
            'team_name': 'Varsity A',
            'session_name': 'Morning Practice',
            'session_date': '2026-04-11',
            'notes': 'Focus on receive drills',
        })

        session = AttendanceSession.objects.get(session_name='Morning Practice')
        self.assertRedirects(
            response,
            f"{reverse('attendance')}?session={session.id}&team={session.team_name}&date={session.session_date.isoformat()}",
        )
        self.assertEqual(session.coach, self.coach)
        self.assertEqual(session.records.count(), 2)

    def test_player_cannot_create_attendance_session(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.post(reverse('attendance'), {
            'action': 'create_session',
            'team_name': 'Varsity A',
            'session_name': 'Blocked Session',
            'session_date': '2026-04-11',
            'notes': '',
        })

        self.assertEqual(response.status_code, 403)
        self.assertFalse(AttendanceSession.objects.filter(session_name='Blocked Session').exists())

    def test_coach_can_mark_attendance_statuses(self):
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Evening Practice',
            session_date=date(2026, 4, 11),
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=self.player_one, status='Absent')
        record_two = AttendanceRecord.objects.create(session=session, player=self.player_two, status='Absent')
        record_one = session.records.get(player=self.player_one)
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('attendance'), {
            'action': 'save_attendance',
            'session_id': str(session.id),
            f'attendance_{record_one.id}': 'Present',
            f'attendance_{record_two.id}': 'Late',
        })

        self.assertRedirects(
            response,
            f"{reverse('attendance')}?session={session.id}&team={session.team_name}&date={session.session_date.isoformat()}",
        )
        record_one.refresh_from_db()
        record_two.refresh_from_db()
        self.assertEqual(record_one.status, 'Present')
        self.assertEqual(record_two.status, 'Late')

    def test_player_cannot_save_attendance_statuses(self):
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Skills Session',
            session_date=date(2026, 4, 11),
            notes='',
        )
        record = AttendanceRecord.objects.create(session=session, player=self.player_one, status='Absent')
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.post(reverse('attendance'), {
            'action': 'save_attendance',
            'session_id': str(session.id),
            f'attendance_{record.id}': 'Present',
        })

        self.assertEqual(response.status_code, 403)
        record.refresh_from_db()
        self.assertEqual(record.status, 'Absent')

    def test_other_coach_cannot_see_save_controls_for_foreign_session(self):
        other_coach = User.objects.create_user(
            username='othercoach@example.com',
            email='othercoach@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=other_coach, role='Coach')
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Private Session',
            session_date=date(2026, 4, 11),
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=self.player_one, status='Absent')
        self.client.login(username='othercoach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + f'?session={session.id}')

        self.assertNotContains(response, 'Save Attendance')
        self.assertNotContains(response, f'attendance_{session.records.first().id}')

    def test_attendance_page_shows_all_status_options(self):
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Detailed Session',
            session_date=date(2026, 4, 11),
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=self.player_one, status='Absent')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + f'?session={session.id}')

        self.assertContains(response, 'value="Present"')
        self.assertContains(response, 'value="Late"')
        self.assertContains(response, 'value="Excused"')
        self.assertContains(response, 'value="Absent"')

    def test_attendance_page_displays_computed_metrics(self):
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Metrics Session',
            session_date=date(2026, 4, 11),
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=self.player_one, status='Present')
        AttendanceRecord.objects.create(session=session, player=self.player_two, status='Late')
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + f'?session={session.id}')

        self.assertContains(response, 'Attendance Metrics')
        self.assertContains(response, 'Tracked Sessions')
        self.assertContains(response, '1')
        self.assertContains(response, 'Average Attendance')
        self.assertContains(response, '100%')
        self.assertContains(response, 'Late Check-Ins')
        self.assertContains(response, 'Excused Absences')

    def test_attendance_page_hides_manual_session_creation_form(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance'))

        self.assertNotContains(response, 'Create Attendance Day')
        self.assertNotContains(response, 'Create Session')

    def test_selected_session_with_no_records_is_backfilled_from_team_roster(self):
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Game Day Attendance',
            session_date=date(2026, 4, 12),
            notes='Pre-match roll call',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + f'?session={session.id}')

        session.refresh_from_db()
        self.assertEqual(session.records.count(), 2)
        self.assertContains(response, self.player_one.name)
        self.assertContains(response, self.player_two.name)

    def test_attendance_page_lists_dates_from_practices_and_games(self):
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=date(2026, 5, 15),
            start_time=time(17, 0),
            end_time=time(19, 0),
            purpose='Serve receive',
        )
        Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Cedars Club',
            court='Court 1',
            match_date=date(2026, 5, 18),
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + '?team=Varsity A')

        self.assertContains(response, '2026-05-15')
        self.assertContains(response, '2026-05-18')

    def test_selecting_booking_date_auto_creates_attendance_day(self):
        PracticeBooking.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            court='Court 1',
            date=date(2026, 5, 15),
            start_time=time(17, 0),
            end_time=time(19, 0),
            purpose='Serve receive',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('attendance') + '?team=Varsity A&date=2026-05-15')

        created_session = AttendanceSession.objects.get(team_name='Varsity A', session_date=date(2026, 5, 15))
        self.assertEqual(created_session.records.count(), 2)
        self.assertContains(response, 'Serve receive')
        self.assertContains(response, self.player_one.name)


class CourtVisualizationFormationTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        self.player_one = VoleyPlayer.objects.create(
            name='Karim Saad',
            dateJoined=date(2026, 1, 10),
            position='Setter',
            jersey_number='4',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach A',
        )
        self.player_two = VoleyPlayer.objects.create(
            name='Rami Tarek',
            dateJoined=date(2026, 1, 12),
            position='Outside Hitter',
            jersey_number='8',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach B',
        )
        self.game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Cedars Club',
            court='Court 1',
            match_date=date(2026, 4, 22),
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        self.entry_one = GameLineup.objects.create(
            game=self.game,
            player=self.player_one,
            assigned_position='Setter',
            jersey_snapshot='4',
            display_order=1,
            formation_x=20,
            formation_y=18,
        )
        self.entry_two = GameLineup.objects.create(
            game=self.game,
            player=self.player_two,
            assigned_position='Outside Hitter',
            jersey_snapshot='8',
            display_order=2,
            formation_x=50,
            formation_y=18,
        )

    def test_coach_can_save_position_based_lineup_layout(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('court_visualization'), {
            'game_id': str(self.game.id),
            f'position_{self.entry_one.id}': 'Outside Hitter',
            f'formation_x_{self.entry_one.id}': '34',
            f'formation_y_{self.entry_one.id}': '24',
            f'position_{self.entry_two.id}': 'Setter',
            f'formation_x_{self.entry_two.id}': '68',
            f'formation_y_{self.entry_two.id}': '40',
        })

        self.assertRedirects(
            response,
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}",
        )
        self.entry_one.refresh_from_db()
        self.entry_two.refresh_from_db()
        self.assertEqual(self.entry_two.display_order, 1)
        self.assertEqual((self.entry_two.formation_x, self.entry_two.formation_y), (20, 18))
        self.assertEqual(self.entry_one.display_order, 2)
        self.assertEqual((self.entry_one.formation_x, self.entry_one.formation_y), (50, 18))

    def test_manual_drag_copy_is_hidden_from_court_page(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}"
        )

        self.assertContains(response, "Changing a starter's position updates the court preview below.")
        self.assertNotContains(response, 'Drag starters on court')
        self.assertNotContains(response, 'Court order')

    def test_court_page_renders_simple_court_layout(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Formation Board')
        self.assertContains(response, 'Opponent Side')
        self.assertNotContains(response, 'Rendered Court Layout')
        self.assertNotContains(response, 'Zone 1')
        self.assertNotContains(response, 'Zone 6')
        self.assertContains(response, self.player_one.jersey_number)
        self.assertContains(response, self.player_two.jersey_number)

    def test_position_changes_ignore_manual_coordinate_posts(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('court_visualization'), {
            'game_id': str(self.game.id),
            f'position_{self.entry_one.id}': 'Setter',
            f'formation_x_{self.entry_one.id}': '34',
            f'formation_y_{self.entry_one.id}': '70',
            f'position_{self.entry_two.id}': 'Outside Hitter',
            f'formation_x_{self.entry_two.id}': '68',
            f'formation_y_{self.entry_two.id}': '80',
        })

        self.assertRedirects(
            response,
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}",
        )
        self.entry_one.refresh_from_db()
        self.entry_two.refresh_from_db()
        self.assertEqual((self.entry_one.formation_x, self.entry_one.formation_y), (20, 18))
        self.assertEqual((self.entry_two.formation_x, self.entry_two.formation_y), (50, 18))

    def test_existing_lower_half_positions_are_normalized_to_team_half(self):
        self.entry_one.formation_y = 82
        self.entry_two.formation_y = 76
        self.entry_one.save(update_fields=['formation_y'])
        self.entry_two.save(update_fields=['formation_y'])
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}"
        )

        self.assertEqual(response.status_code, 200)
        self.entry_one.refresh_from_db()
        self.entry_two.refresh_from_db()
        self.assertEqual(self.entry_one.formation_y, 18)
        self.assertEqual(self.entry_two.formation_y, 24)

    def test_overlapping_saved_starters_are_respaced_on_load(self):
        self.entry_one.formation_x = 20
        self.entry_one.formation_y = 22
        self.entry_two.formation_x = 20
        self.entry_two.formation_y = 28
        self.entry_one.save(update_fields=['formation_x', 'formation_y'])
        self.entry_two.save(update_fields=['formation_x', 'formation_y'])
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(
            f"{reverse('court_visualization')}?team={self.game.team_name}&date={self.game.match_date.isoformat()}"
        )

        self.assertEqual(response.status_code, 200)
        self.entry_one.refresh_from_db()
        self.entry_two.refresh_from_db()
        self.assertEqual((self.entry_one.formation_x, self.entry_one.formation_y), (20, 18))
        self.assertEqual((self.entry_two.formation_x, self.entry_two.formation_y), (50, 18))

    def test_game_query_parameter_selects_specific_game(self):
        self.client.login(username='coach@example.com', password='SecurePass123')
        second_game = Game.objects.create(
            coach=self.coach,
            team_name=self.game.team_name,
            opponent='Late Match',
            court='Court 2',
            match_date=self.game.match_date + timedelta(days=1),
            start_time=time(19, 0),
            end_time=time(21, 0),
            status='Scheduled',
        )
        build_game_lineup(second_game)

        response = self.client.get(reverse('court_visualization'), {
            'game': second_game.id,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Late Match')

    def test_player_view_shows_team_and_demo_opponent_circles(self):
        player_user = User.objects.create_user(
            username='courtplayer@example.com',
            email='courtplayer@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(
            user=player_user,
            role='Player',
            linked_player=self.player_one,
        )
        self.client.login(username='courtplayer@example.com', password='SecurePass123')

        response = self.client.get(reverse('court_visualization'), {
            'game': self.game.id,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.player_one.jersey_number)
        self.assertContains(response, self.player_two.jersey_number)
        self.assertContains(response, '21')
        self.assertContains(response, '26')
        self.assertNotContains(response, 'No opponent lineup available yet.')


class PlayerStatsViewTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        self.player_user = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )
        self.other_player_user = User.objects.create_user(
            username='otherplayer@example.com',
            email='otherplayer@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        self.player_profile = UserProfile.objects.create(user=self.player_user, role='Player')
        UserProfile.objects.create(user=self.other_player_user, role='Player')
        self.player = VoleyPlayer.objects.create(
            name='Nadine Saab',
            dateJoined=date(2026, 1, 10),
            position='Libero',
            jersey_number='6',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach A',
            total_aces=12,
            total_blocks=4,
            serve_percentage='91.50',
            win_rate='68.00',
            total_kills=15,
            total_receptions=42,
            total_digs=30,
            service_aces=8,
        )
        self.player_profile.linked_player = self.player
        self.player_profile.save(update_fields=['linked_player'])

    def test_coach_can_view_player_stats(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('player_stats', args=[self.player.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nadine Saab')
        self.assertContains(response, '42')
        self.assertContains(response, '91.50%')

    def test_linked_player_can_view_own_stats(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('player_stats', args=[self.player.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Total Digs')

    def test_unlinked_player_cannot_view_other_player_stats(self):
        self.client.login(username='otherplayer@example.com', password='SecurePass123')

        response = self.client.get(reverse('player_stats', args=[self.player.id]))

        self.assertEqual(response.status_code, 403)

    def test_player_stats_hides_workload_watch(self):
        today = timezone.localdate()
        self.player.status = 'Injured'
        self.player.save(update_fields=['status'])
        AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Recovery Session',
            session_date=today,
            notes='',
        )
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('player_stats', args=[self.player.id]))

        self.assertNotContains(response, 'Workload Watch')
        self.assertNotContains(response, 'Player is already marked injured')

    def test_coach_can_open_player_statistics_update_page(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('update_player_statistics', args=[self.player.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Update Stats')
        self.assertContains(response, 'Total Aces')

    def test_coach_can_update_player_statistics_and_return_to_roster(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_player_statistics', args=[self.player.id]), {
            'total_aces': '20',
            'total_blocks': '9',
            'serve_percentage': '95.25',
            'win_rate': '71.50',
            'total_kills': '22',
            'total_receptions': '48',
            'total_digs': '36',
            'service_aces': '10',
        })

        self.assertRedirects(response, f"{reverse('dashboard')}?team={self.player.team_name}&player={self.player.id}")
        self.player.refresh_from_db()
        self.assertEqual(self.player.total_aces, 20)
        self.assertEqual(self.player.total_blocks, 9)
        self.assertEqual(str(self.player.serve_percentage), '95.25')
        self.assertEqual(str(self.player.win_rate), '71.50')
        self.assertEqual(self.player.total_kills, 22)
        self.assertEqual(self.player.total_receptions, 48)
        self.assertEqual(self.player.total_digs, 36)
        self.assertEqual(self.player.service_aces, 10)

    def test_admin_can_update_player_statistics(self):
        admin_user = User.objects.create_user(
            username='adminstats@example.com',
            email='adminstats@example.com',
            password='SecurePass123',
            is_staff=True,
        )
        UserProfile.objects.create(user=admin_user, role='Admin')
        self.client.login(username='adminstats@example.com', password='SecurePass123')

        response = self.client.post(reverse('update_player_statistics', args=[self.player.id]), {
            'total_aces': '18',
            'total_blocks': '7',
            'serve_percentage': '92.50',
            'win_rate': '70.00',
            'total_kills': '19',
            'total_receptions': '45',
            'total_digs': '32',
            'service_aces': '9',
        })

        self.assertRedirects(response, f"{reverse('dashboard')}?team={self.player.team_name}&player={self.player.id}")
        self.player.refresh_from_db()
        self.assertEqual(self.player.total_aces, 18)

    def test_player_cannot_access_player_statistics_update_page(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('update_player_statistics', args=[self.player.id]))

        self.assertEqual(response.status_code, 403)

    def test_parent_cannot_access_player_statistics_update_page(self):
        parent_user = User.objects.create_user(
            username='parentstats@example.com',
            email='parentstats@example.com',
            password='SecurePass123',
        )
        parent_profile = UserProfile.objects.create(user=parent_user, role='Parent')
        parent_profile.linked_player = self.player
        parent_profile.save(update_fields=['linked_player'])
        self.client.login(username='parentstats@example.com', password='SecurePass123')

        response = self.client.get(reverse('update_player_statistics', args=[self.player.id]))

        self.assertEqual(response.status_code, 403)


class SmartTrainViewTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username='coach@example.com',
            email='coach@example.com',
            password='SecurePass123',
        )
        self.player_user = User.objects.create_user(
            username='player@example.com',
            email='player@example.com',
            password='SecurePass123',
        )
        UserProfile.objects.create(user=self.coach, role='Coach')
        UserProfile.objects.create(user=self.player_user, role='Player')

        self.player = VoleyPlayer.objects.create(
            name='Nadine Saab',
            dateJoined=date(2026, 1, 10),
            position='Outside Hitter',
            jersey_number='10',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach A',
            total_aces=8,
            total_blocks=4,
            serve_percentage='68.00',
            win_rate='55.00',
            total_kills=10,
            total_receptions=9,
            total_digs=7,
            service_aces=2,
        )
        self.teammate = VoleyPlayer.objects.create(
            name='Maya Haddad',
            dateJoined=date(2026, 1, 11),
            position='Outside Hitter',
            jersey_number='7',
            team_name='Varsity A',
            status='Active',
            salary='1000.00',
            contactPerson='Coach B',
            total_aces=16,
            total_blocks=10,
            serve_percentage='82.00',
            win_rate='70.00',
            total_kills=22,
            total_receptions=15,
            total_digs=16,
            service_aces=6,
        )
        session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Morning Practice',
            session_date=date(2026, 4, 11),
            notes='',
        )
        AttendanceRecord.objects.create(session=session, player=self.player, status='Absent')
        AttendanceRecord.objects.create(session=session, player=self.teammate, status='Present')
        follow_up_session = AttendanceSession.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            session_name='Late April Practice',
            session_date=date(2026, 4, 25),
            notes='',
        )
        AttendanceRecord.objects.create(session=follow_up_session, player=self.player, status='Present')
        game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Cedars Club',
            court='Court 1',
            match_date=date(2026, 4, 22),
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        MatchStatistics.objects.create(
            player=self.player,
            game=game,
            points_scored=6,
            assists=1,
            blocks=1,
            aces=1,
            errors=4,
        )
        later_game = Game.objects.create(
            coach=self.coach,
            team_name='Varsity A',
            opponent='Falcons Club',
            court='Court 2',
            match_date=date(2026, 4, 29),
            start_time=time(18, 0),
            end_time=time(20, 0),
            status='Scheduled',
        )
        MatchStatistics.objects.create(
            player=self.player,
            game=later_game,
            points_scored=10,
            assists=2,
            blocks=2,
            aces=2,
            errors=1,
        )

    def test_smarttrain_waits_for_generate_before_showing_analysis(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(reverse('smarttrain'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SmartTrain')
        self.assertContains(response, 'Generate')
        self.assertContains(response, 'SmartTrain Results')
        self.assertContains(response, 'Select a team and player, then generate a SmartTrain plan.')
        self.assertNotContains(response, 'Attendance Consistency')
        self.assertNotContains(response, 'Performance Weaknesses')
        self.assertNotContains(response, 'Coach-Editable Training Plan')

    def test_coach_can_generate_recent_form_analysis(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.get(
            reverse('smarttrain') + f'?team={self.player.team_name}&player={self.player.id}&generate=1'
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'SmartTrain Analysis for {self.player.name}')
        self.assertContains(response, 'Attendance Insight')
        self.assertContains(response, 'Performance Gap')
        self.assertContains(response, 'Recommended Focus')
        self.assertContains(response, 'Coach-Editable Training Plan')
        self.assertContains(response, 'Attendance Consistency')
        self.assertContains(response, 'Performance Weaknesses')
        self.assertContains(response, self.player.name)
        self.assertContains(response, 'Last 2 tracked team dates')
        self.assertContains(response, 'Using the last 2 recorded matches plus roster totals')

    def test_smarttrain_plan_can_be_modified_and_saved(self):
        self.client.login(username='coach@example.com', password='SecurePass123')

        response = self.client.post(
            reverse('smarttrain'),
            {
                'team': self.player.team_name,
                'player': str(self.player.id),
                'saved_plan': 'Custom coach plan with extra serve reps and attendance checkpoints.',
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('smarttrain')}?team={self.player.team_name}&player={self.player.id}&generate=1",
        )
        plan = SmartTrainPlan.objects.get(player=self.player)
        self.assertEqual(plan.saved_plan, 'Custom coach plan with extra serve reps and attendance checkpoints.')
        self.assertIsNone(plan.analysis_date)
        self.assertIn('Consistency', plan.attendance_summary)
        self.assertIn('Focus Areas', plan.performance_summary)
        self.assertTrue(plan.generated_plan)

        follow_response = self.client.get(
            f"{reverse('smarttrain')}?team={self.player.team_name}&player={self.player.id}&generate=1"
        )
        self.assertNotContains(follow_response, 'SmartTrain plan saved successfully.')
        self.assertContains(follow_response, 'Save Training Plan')

    def test_player_cannot_access_smarttrain(self):
        self.client.login(username='player@example.com', password='SecurePass123')

        response = self.client.get(reverse('smarttrain'))

        self.assertEqual(response.status_code, 403)
