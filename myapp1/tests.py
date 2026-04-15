from datetime import date, time

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .forms import EmailAuthenticationForm, PracticeBookingForm
from .models import Announcement, AttendanceRecord, AttendanceSession, Game, PracticeBooking, UserProfile, VoleyPlayer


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

        self.assertRedirects(response, reverse('dashboard'))

    def test_user_can_login_with_email(self):
        response = self.client.post(reverse('login'), {
            'username': 'test@gmail.com',
            'password': 'SecurePass123',
        })

        self.assertRedirects(response, reverse('dashboard'))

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


class PracticeBookingConflictTests(TestCase):
    def setUp(self):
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
            match_date=date(2026, 4, 20),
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

        response = self.client.post(reverse('booking'), {
            'team_name': 'Varsity A',
            'court': 'Court 1',
            'date': '2026-04-15',
            'start_time': '17:00',
            'end_time': '19:00',
            'purpose': 'Serve receive',
        })

        self.assertRedirects(response, reverse('booking'))
        self.assertEqual(PracticeBooking.objects.count(), 1)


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
        self.assertRedirects(response, f"{reverse('attendance')}?session={session.id}")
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

        self.assertRedirects(response, f"{reverse('attendance')}?session={session.id}")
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
