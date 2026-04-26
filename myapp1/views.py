from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User, Group
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import models, transaction
from django.http import HttpResponse
from django.urls import reverse
from datetime import datetime, timedelta
import csv
from decimal import Decimal
from django.utils.http import url_has_allowed_host_and_scheme
from types import SimpleNamespace
from django.utils import timezone
from io import BytesIO
from functools import wraps
from PIL import Image, ImageDraw, ImageFont

from .models import (
    AdminActivityLog,
    Announcement,
    AnnouncementRead,
    AnnouncementReply,
    AttendanceRecord,
    AttendanceSession,
    Court,
    Drill,
    Game,
    GameLineup,
    MatchStatistics,
    Payment,
    PracticeBooking,
    SmartTrainPlan,
    Team,
    UserProfile,
    VoleyPlayer,
)
from .forms import (
    AnnouncementForm,
    AttendanceSessionForm,
    CourtForm,
    EmailAuthenticationForm,
    GameForm,
    MatchStatisticsForm,
    PracticeBookingForm,
    ProfileUpdateForm,
    SignUpForm,
    SmartTrainPlanForm,
    TeamForm,
    UserUpdateForm,
    VoleyPlayerForm,
    DrillForm,
    get_team_choices,
)


def ensure_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def user_is_admin(user):
    """Check if the user is an Admin."""
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def user_is_coach(user):
    """Check if the user is a Coach."""
    if not user.is_authenticated:
        return False
    if user_is_admin(user):
        return True
    profile = ensure_profile(user)
    return profile.role == 'Coach'


def user_can_manage_game(user, game):
    return user_is_admin(user) or (user.is_authenticated and game.coach_id == user.id)


def user_is_player(user):
    """Check if the user is a Player."""
    if not user.is_authenticated:
        return False
    profile = ensure_profile(user)
    return profile.role == 'Player'

def user_is_parent(user):
    """Check if the user is a Parent."""
    if not user.is_authenticated:
        return False
    profile = ensure_profile(user)
    return profile.role == 'Parent'


def user_has_chat_access(user):
    if not user.is_authenticated:
        return False
    if user_is_admin(user):
        return False
    profile = ensure_profile(user)
    return profile.role in ['Coach', 'Player', 'Parent']


def user_is_pending(user):
    if not user.is_authenticated or user_is_admin(user):
        return False
    profile = ensure_profile(user)
    return profile.role == 'Pending'


def get_pending_approval_redirect(request):
    if request.user.is_authenticated and user_is_pending(request.user):
        return redirect('pending_approval')
    return None


def redirect_pending_users(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        pending_redirect = get_pending_approval_redirect(request)
        if pending_redirect:
            return pending_redirect
        return view_func(request, *args, **kwargs)

    return wrapped


def get_user_chat_team_names(user):
    if not user.is_authenticated:
        return set()
    profile = ensure_profile(user)
    if profile.role == 'Coach':
        return set(get_user_managed_team_names(user))
    if profile.role == 'Player' and profile.linked_player:
        return {profile.linked_player.team_name}
    return set()


def users_can_direct_chat(user_one, user_two):
    if not user_one.is_authenticated or not user_two.is_authenticated:
        return False

    profile_one = ensure_profile(user_one)
    profile_two = ensure_profile(user_two)
    if profile_one.role == 'Pending' or profile_two.role == 'Pending':
        return False

    roles = {profile_one.role, profile_two.role}

    if roles == {'Parent', 'Coach'}:
        parent_profile = profile_one if profile_one.role == 'Parent' else profile_two
        coach_user = user_one if profile_one.role == 'Coach' else user_two
        if not parent_profile.linked_player or not parent_profile.linked_player.team_name:
            return False
        return parent_profile.linked_player.team_name in get_user_managed_team_names(coach_user)

    if 'Parent' in roles:
        return False

    shared_team_names = get_user_chat_team_names(user_one) & get_user_chat_team_names(user_two)
    if not shared_team_names:
        return False

    if roles == {'Coach', 'Player'}:
        return True
    if roles == {'Player'}:
        return True
    return False


def get_or_create_direct_chat_thread(user_one, user_two, related_announcement=None):
    if not users_can_direct_chat(user_one, user_two):
        raise PermissionDenied

    thread = (
        ChatThread.objects.filter(thread_type='direct')
        .filter(participants=user_one)
        .filter(participants=user_two)
        .distinct()
        .first()
    )
    if thread is None:
        thread = ChatThread.objects.create(
            title=f'{user_one.get_full_name() or user_one.username} & {user_two.get_full_name() or user_two.username}',
            thread_type='direct',
            related_announcement=related_announcement,
        )
        thread.participants.add(user_one, user_two)
    elif related_announcement and thread.related_announcement_id is None:
        thread.related_announcement = related_announcement
        thread.save(update_fields=['related_announcement'])

    return thread


def get_accessible_chat_threads(user):
    if not user_has_chat_access(user):
        return ChatThread.objects.none()

    profile = ensure_profile(user)
    accessible_thread_ids = set()

    team_names = set()
    if profile.role == 'Coach':
        team_names.update(get_user_managed_team_names(user))
    elif profile.role == 'Player' and profile.linked_player:
        team_names.add(profile.linked_player.team_name)

    for team_name in team_names:
        thread = ensure_team_chat_thread(team_name)
        accessible_thread_ids.add(thread.id)
        thread.participants.add(user)

    for contact in get_available_direct_chat_users(user):
        thread = get_or_create_direct_chat_thread(user, contact)
        accessible_thread_ids.add(thread.id)

    direct_threads = ChatThread.objects.filter(thread_type='direct', participants=user).distinct()
    accessible_thread_ids.update(direct_threads.values_list('id', flat=True))

    return ChatThread.objects.filter(id__in=accessible_thread_ids).prefetch_related('participants', 'messages__sender').distinct()


def user_can_access_chat_thread(user, thread):
    if not user.is_authenticated:
        return False
    if not user_has_chat_access(user):
        return False
    return get_accessible_chat_threads(user).filter(id=thread.id).exists()


def get_available_direct_chat_users(user):
    if not user_has_chat_access(user):
        return []

    profile = ensure_profile(user)
    contacts = {}

    if profile.role == 'Coach':
        team_names = get_user_managed_team_names(user)
        player_profiles = (
            UserProfile.objects.select_related('user', 'linked_player')
            .filter(role='Player', linked_player__team_name__in=team_names)
            .exclude(user=user)
        )
        for player_profile in player_profiles:
            contacts[player_profile.user_id] = player_profile.user
    elif profile.role == 'Player' and profile.linked_player:
        team_name = profile.linked_player.team_name
        teammate_profiles = (
            UserProfile.objects.select_related('user', 'linked_player')
            .filter(role='Player', linked_player__team_name=team_name)
            .exclude(user=user)
        )
        for teammate_profile in teammate_profiles:
            contacts[teammate_profile.user_id] = teammate_profile.user

        coach_profiles = UserProfile.objects.select_related('user').filter(role='Coach')
        for coach_profile in coach_profiles:
            if team_name in get_user_managed_team_names(coach_profile.user):
                contacts[coach_profile.user_id] = coach_profile.user
    elif profile.role == 'Parent':
        if not profile.linked_player or not profile.linked_player.team_name:
            return []

        team_name = profile.linked_player.team_name
        coach_profiles = UserProfile.objects.select_related('user').filter(role='Coach')
        for coach_profile in coach_profiles:
            if team_name in get_user_managed_team_names(coach_profile.user):
                contacts[coach_profile.user_id] = coach_profile.user

    return sorted(
        contacts.values(),
        key=lambda contact: (contact.get_full_name() or contact.username).lower(),
    )


def get_chat_thread_preview(thread):
    last_message = thread.messages.order_by('-created_at').select_related('sender').first()
    if last_message:
        return {
            'sender_name': last_message.sender.get_full_name() or last_message.sender.username,
            'body': last_message.body,
            'created_at': last_message.created_at,
        }

    if thread.thread_type == 'team':
        return {
            'sender_name': '',
            'body': 'Start the team conversation here.',
            'created_at': thread.created_at,
        }

    return {
        'sender_name': '',
        'body': 'Start a direct conversation here.',
        'created_at': thread.created_at,
    }


def build_chat_thread_cards(user):
    threads = list(get_accessible_chat_threads(user))
    cards = []

    for thread in threads:
        preview = get_chat_thread_preview(thread)
        other_participants = [
            participant
            for participant in thread.participants.all()
            if participant.id != user.id
        ]
        cards.append({
            'thread': thread,
            'preview': preview,
            'other_participants': other_participants,
        })

    cards.sort(key=lambda card: card['preview']['created_at'], reverse=True)
    return cards


def user_can_manage_attendance_session(user, session):
    return user_is_admin(user) or (user.is_authenticated and session.coach_id == user.id)


def get_booking_conflict_warning(form):
    if not form:
        return ''

    non_field_errors = form.non_field_errors()
    if PracticeBookingForm.CONFLICT_ERROR in non_field_errors:
        return 'That time slot is already booked. Choose a different court or adjust the session time.'

    return ''


def get_parent_payment_defaults(reference_date):
    month_label = reference_date.strftime('%B %Y')
    next_month = reference_date.replace(day=28) + timedelta(days=4)
    due_date = next_month.replace(day=1) - timedelta(days=1)
    return {
        'month': month_label,
        'amount': Decimal('150.00'),
        'due_date': due_date,
    }


TEAM_HALF_TOP_BOUNDARY = 8
TEAM_HALF_BOTTOM_BOUNDARY = 46

DEFAULT_FORMATION_COORDINATES = {
    1: (20, 18),
    2: (50, 18),
    3: (80, 18),
    4: (20, 40),
    5: (50, 40),
    6: (80, 40),
}
FORMATION_OVERLAP_THRESHOLD = 12
LINEUP_POSITION_PRIORITY = {
    'Setter': 1,
    'Libero': 2,
    'Outside Hitter': 3,
    'Middle Blocker': 4,
    'Opposite': 5,
    'Defensive Specialist': 6,
}


def get_default_formation_coordinates(display_order):
    return DEFAULT_FORMATION_COORDINATES.get(
        display_order,
        (20 + ((display_order - 1) % 3) * 30, TEAM_HALF_BOTTOM_BOUNDARY),
    )


def get_opponent_formation_coordinates(display_order):
    formation_x, formation_y = get_default_formation_coordinates(display_order)
    return formation_x, 100 - formation_y


def get_lineup_position_priority(assigned_position, fallback_order=99):
    return LINEUP_POSITION_PRIORITY.get(assigned_position, fallback_order)


def normalize_team_half_coordinates(formation_x, formation_y):
    normalized_x = min(max(int(formation_x), 6), 94)
    normalized_y = int(formation_y)

    if normalized_y > 50:
        normalized_y = 100 - normalized_y

    normalized_y = min(max(normalized_y, TEAM_HALF_TOP_BOUNDARY), TEAM_HALF_BOTTOM_BOUNDARY)
    return normalized_x, normalized_y


def build_court_slots(entries, opponent=False):
    slots = []

    for display_order in range(1, 7):
        default_x, default_y = (
            get_opponent_formation_coordinates(display_order)
            if opponent else
            get_default_formation_coordinates(display_order)
        )
        entry = entries[display_order - 1] if len(entries) >= display_order else None

        if entry:
            formation_x = entry.formation_x
            formation_y = entry.formation_y
            if opponent:
                formation_x, formation_y = get_opponent_formation_coordinates(display_order)
            else:
                formation_x, formation_y = normalize_team_half_coordinates(formation_x, formation_y)
        else:
            formation_x, formation_y = default_x, default_y

        slots.append(
            SimpleNamespace(
                id=f"{'opponent' if opponent else 'team'}-slot-{display_order}",
                display_order=display_order,
                formation_x=formation_x,
                formation_y=formation_y,
                has_player=bool(entry),
                entry=entry,
                jersey_snapshot=entry.jersey_snapshot if entry else '',
            )
        )

    return slots


def build_demo_opponent_entries(game):
    demo_positions = [
        'Setter',
        'Outside Hitter',
        'Libero',
        'Middle Blocker',
        'Opposite',
        'Outside Hitter',
    ]
    entries = []

    for index, position in enumerate(demo_positions, start=1):
        formation_x, formation_y = get_opponent_formation_coordinates(index)
        jersey_number = str(20 + index)
        entries.append(
            SimpleNamespace(
                id=f"opp-demo-{game.id}-{index}",
                jersey_snapshot=jersey_number,
                assigned_position=position,
                display_order=index,
                formation_x=formation_x,
                formation_y=formation_y,
                player=SimpleNamespace(
                    name=f'{game.opponent} Player {index}',
                    position=position,
                    jersey_number=jersey_number,
                ),
            )
        )

    return entries


def lineup_positions_overlap(lineup_positions, minimum_spacing=FORMATION_OVERLAP_THRESHOLD):
    for index, current in enumerate(lineup_positions):
        for other in lineup_positions[index + 1:]:
            horizontal_gap = current['formation_x'] - other['formation_x']
            vertical_gap = current['formation_y'] - other['formation_y']
            if (horizontal_gap * horizontal_gap) + (vertical_gap * vertical_gap) < (minimum_spacing * minimum_spacing):
                return current, other
    return None


def build_game_lineup(game):
    GameLineup.objects.filter(game=game).delete()

    players = VoleyPlayer.objects.filter(
        status='Active',
        team_name=game.team_name,
    ).order_by('name')

    for index, player in enumerate(players[:12], start=1):
        default_x, default_y = get_default_formation_coordinates(index)
        GameLineup.objects.create(
            game=game,
            player=player,
            assigned_position=player.position,
            jersey_snapshot=player.jersey_number or '',
            display_order=index,
            formation_x=default_x,
            formation_y=default_y,
        )


def build_attendance_records(session):
    AttendanceRecord.objects.filter(session=session).delete()

    players = VoleyPlayer.objects.filter(
        status='Active',
        team_name=session.team_name,
    ).order_by('name')

    for player in players:
        AttendanceRecord.objects.create(
            session=session,
            player=player,
            status='Absent',
        )


def ensure_attendance_records(session):
    if session.records.exists():
        return
    build_attendance_records(session)


def get_attendance_date_choices(selected_team=''):
    attendance_dates = AttendanceSession.objects.all()
    booking_dates = PracticeBooking.objects.all()
    game_dates = Game.objects.all()

    if selected_team:
        attendance_dates = attendance_dates.filter(team_name=selected_team)
        booking_dates = booking_dates.filter(team_name=selected_team)
        game_dates = game_dates.filter(team_name=selected_team)

    all_dates = {
        *attendance_dates.values_list('session_date', flat=True),
        *booking_dates.values_list('date', flat=True),
        *game_dates.values_list('match_date', flat=True),
    }
    return sorted(all_dates, reverse=True)


def build_attendance_session_defaults(team_name, selected_date):
    game = Game.objects.filter(team_name=team_name, match_date=selected_date).order_by('start_time').first()
    if game:
        return {
            'session_name': f'Game Day vs {game.opponent}',
            'notes': f'Attendance created from scheduled game at {game.start_time.strftime("%H:%M")}.',
        }

    booking = PracticeBooking.objects.filter(team_name=team_name, date=selected_date).order_by('start_time').first()
    if booking:
        return {
            'session_name': booking.purpose or f'{team_name} Practice',
            'notes': f'Attendance created from practice booking on {booking.court}.',
        }

    return {
        'session_name': f'{team_name} Attendance Day',
        'notes': 'Attendance created from the attendance planner.',
    }


def get_or_create_attendance_session_for_team_date(user, team_name, selected_date):
    session = AttendanceSession.objects.filter(
        team_name=team_name,
        session_date=selected_date,
    ).order_by('-created_at').first()
    if session:
        ensure_attendance_records(session)
        return session

    if not team_name or not selected_date:
        return None

    session_defaults = build_attendance_session_defaults(team_name, selected_date)
    session = AttendanceSession.objects.create(
        coach=user,
        team_name=team_name,
        session_date=selected_date,
        **session_defaults,
    )
    build_attendance_records(session)
    log_admin_activity(
        user,
        'Created attendance session',
        'AttendanceSession',
        str(session),
        f'{session.team_name} on {session.session_date}'
    )
    return session


def calculate_booking_suitability_score(candidate_date, start_time, court_name, team_name, existing_bookings):
    """
    Calculate a suitability score for a booking option.
    Higher score = better option.
    """
    score = 0
    
    # Time slot scoring (16-18 is best: 30 points, 18-20: 20 points, 20-22: 10 points)
    time_slot_scores = {'16:00': 30, '18:00': 20, '20:00': 10}
    score += time_slot_scores.get(start_time, 5)
    
    # Day preference (weekdays better during season: 15 points, weekends: 10 points)
    if candidate_date.weekday() < 5:  # Monday-Friday
        score += 15
    else:  # Saturday-Sunday
        score += 10
    
    # Court availability (courts with fewer existing bookings: up to 15 points)
    court_bookings_count = sum(
        1 for booking in existing_bookings
        if booking.court == court_name
    )
    if court_bookings_count == 0:
        score += 15
    elif court_bookings_count == 1:
        score += 10
    else:
        score += max(0, 15 - (court_bookings_count * 2))
    
    # Team consistency (if team has other bookings nearby: 10 points)
    if team_name:
        team_bookings = [
            booking for booking in existing_bookings
            if booking.team_name == team_name and booking.court == court_name
        ]
        if team_bookings:
            score += 10
    
    return score


def build_booking_recommendations(team_name='', limit=3):
    available_courts = [court.name for court in Court.objects.filter(is_available=True).order_by('name')]
    if not available_courts:
        available_courts = [value for value, _ in PracticeBooking.COURT_CHOICES]

    standard_time_slots = [
        ('16:00', '18:00', 'After-school training window'),
        ('18:00', '20:00', 'Prime evening team session'),
        ('20:00', '22:00', 'Late practice slot with fewer conflicts'),
    ]

    today = timezone.localdate()
    existing_bookings = PracticeBooking.objects.filter(
        date__gte=today,
        date__lte=today + timedelta(days=10),
    ).order_by('date', 'start_time')

    recommendations = []
    for day_offset in range(0, 10):
        candidate_date = today + timedelta(days=day_offset)

        for court_name in available_courts:
            court_bookings = [
                booking for booking in existing_bookings
                if booking.date == candidate_date and booking.court == court_name
            ]

            for start_time, end_time, reason in standard_time_slots:
                overlapping_booking = next(
                    (
                        booking for booking in court_bookings
                        if booking.start_time.strftime('%H:%M') < end_time
                        and booking.end_time.strftime('%H:%M') > start_time
                    ),
                    None,
                )
                if overlapping_booking:
                    continue

                # Calculate suitability score
                suitability_score = calculate_booking_suitability_score(
                    candidate_date, start_time, court_name, team_name, existing_bookings
                )

                recommendation_reason = reason
                if team_name:
                    same_team_recent = any(
                        booking.team_name == team_name and booking.date == candidate_date
                        for booking in existing_bookings
                    )
                    if not same_team_recent:
                        recommendation_reason = f'{reason} and keeps {team_name} on an open day'

                recommendations.append({
                    'team_name': team_name,
                    'court': court_name,
                    'date': candidate_date.isoformat(),
                    'start_time': start_time,
                    'end_time': end_time,
                    'purpose': 'Team practice',
                    'reason': recommendation_reason,
                    'suitability_score': suitability_score,
                })

                if len(recommendations) >= limit * 2:  # Get more options before filtering
                    break
            if len(recommendations) >= limit * 2:
                break
        if len(recommendations) >= limit * 2:
            break
    
    # Sort by suitability score (highest first) and add rank
    recommendations.sort(key=lambda x: x['suitability_score'], reverse=True)
    recommendations = recommendations[:limit]
    
    for index, recommendation in enumerate(recommendations, start=1):
        recommendation['rank'] = index
        recommendation['rank_label'] = f"{index}{'st' if index == 1 else 'nd' if index == 2 else 'rd'} Best Option"
    
    return recommendations


def get_booking_form_initial_data(request):
    initial_data = {}
    for field_name in ['team_name', 'court', 'date', 'start_time', 'end_time', 'purpose']:
        value = request.GET.get(field_name)
        if value:
            initial_data[field_name] = value
    return initial_data


BOOKING_CALENDAR_START_HOUR = 7
BOOKING_CALENDAR_END_HOUR = 20
BOOKING_CALENDAR_HOUR_HEIGHT = 64
BOOKING_CALENDAR_COURT_STYLES = {
    'Court 1': {
        'color_key': 'main',
        'legend_label': 'Main Court',
    },
    'Court 2': {
        'color_key': 'practice',
        'legend_label': 'Practice Court',
    },
    'Court 3': {
        'color_key': 'training',
        'legend_label': 'Training Room',
    },
}


def get_booking_calendar_week_start(request):
    requested_week = request.GET.get('week_start')
    if requested_week:
        try:
            parsed_week = datetime.strptime(requested_week, '%Y-%m-%d').date()
            return parsed_week - timedelta(days=parsed_week.weekday())
        except ValueError:
            pass

    today = timezone.localdate()
    return today - timedelta(days=today.weekday())


def get_booking_calendar_style(court_name):
    default_style = {
        'color_key': 'main',
        'legend_label': 'Main Court',
    }
    return BOOKING_CALENDAR_COURT_STYLES.get(court_name, default_style)


def build_booking_calendar(bookings, manageable_booking_ids, week_start):
    """
    Build the weekly booking calendar.
    This function creates the day.events list used by booking.html.
    """
    bookings = list(bookings)

    week_days = []
    for day_offset in range(7):
        current_day = week_start + timedelta(days=day_offset)
        week_days.append({
            'date': current_day,
            'iso': current_day.isoformat(),
            'weekday': current_day.strftime('%a'),
            'day_number': current_day.day,
            'events': [],
        })

    day_lookup = {day['date']: day for day in week_days}
    total_minutes = (BOOKING_CALENDAR_END_HOUR - BOOKING_CALENDAR_START_HOUR) * 60
    calendar_start_minutes = BOOKING_CALENDAR_START_HOUR * 60
    calendar_end_minutes = BOOKING_CALENDAR_END_HOUR * 60

    for booking in bookings:
        booking_day = day_lookup.get(booking.date)
        if booking_day is None:
            continue

        start_minutes_from_day_start = booking.start_time.hour * 60 + booking.start_time.minute
        end_minutes_from_day_start = booking.end_time.hour * 60 + booking.end_time.minute

        if end_minutes_from_day_start <= calendar_start_minutes or start_minutes_from_day_start >= calendar_end_minutes:
            continue

        visible_start = max(start_minutes_from_day_start, calendar_start_minutes)
        visible_end = min(end_minutes_from_day_start, calendar_end_minutes)

        top_offset = ((visible_start - calendar_start_minutes) / 60) * BOOKING_CALENDAR_HOUR_HEIGHT
        height = max(52, ((visible_end - visible_start) / 60) * BOOKING_CALENDAR_HOUR_HEIGHT)
        style = get_booking_calendar_style(booking.court)

        booking_day['events'].append({
            'id': booking.id,
            'title': booking.purpose or 'Team practice',
            'team_name': booking.team_name,
            'court': booking.court,
            'coach_label': booking.coach.get_full_name() or booking.coach.username,
            'time_label': f"{booking.start_time.strftime('%H:%M')} - {booking.end_time.strftime('%H:%M')}",
            'top_offset': round(top_offset, 2),
            'height': round(height, 2),
            'color_key': style['color_key'],
            'legend_label': style['legend_label'],
            'can_manage': booking.id in manageable_booking_ids,
        })

    for day in week_days:
        day['events'].sort(key=lambda event: (event['top_offset'], event['title']))

    time_labels = []
    hour_lines = []
    for hour in range(BOOKING_CALENDAR_START_HOUR, BOOKING_CALENDAR_END_HOUR + 1):
        offset = (hour - BOOKING_CALENDAR_START_HOUR) * BOOKING_CALENDAR_HOUR_HEIGHT
        time_labels.append({
            'label': f'{hour}:00',
            'offset': offset,
        })
        if hour < BOOKING_CALENDAR_END_HOUR:
            hour_lines.append({
                'offset': offset,
            })

    legend = []
    for court_name, style in BOOKING_CALENDAR_COURT_STYLES.items():
        legend.append({
            'court': court_name,
            'label': style['legend_label'],
            'color_key': style['color_key'],
        })

    return {
        'week_start': week_start,
        'week_end': week_start + timedelta(days=6),
        'week_label': f"Week of {week_start.strftime('%B %d, %Y')}",
        'previous_week': (week_start - timedelta(days=7)).isoformat(),
        'next_week': (week_start + timedelta(days=7)).isoformat(),
        'days': week_days,
        'time_labels': time_labels,
        'hour_lines': hour_lines,
        'column_height': (total_minutes / 60) * BOOKING_CALENDAR_HOUR_HEIGHT,
        'legend': legend,
    }


DASHBOARD_SCHEDULE_TIME_SLOTS = [
    ('15:00', '17:00'),
    ('17:00', '19:00'),
    ('19:00', '21:00'),
]


def get_available_scheduler_courts():
    courts = list(Court.objects.filter(is_available=True).order_by('name').values_list('name', flat=True))
    if courts:
        return courts
    return [value for value, _ in PracticeBooking.COURT_CHOICES]


def build_dashboard_schedule_calendar(days=7):
    today = timezone.localdate()
    schedule_dates = [today + timedelta(days=offset) for offset in range(days)]
    available_courts = get_available_scheduler_courts()

    bookings = list(
        PracticeBooking.objects.filter(
            date__gte=today,
            date__lte=schedule_dates[-1],
            court__in=available_courts,
        ).select_related('coach').order_by('date', 'start_time')
    )
    games = list(
        Game.objects.filter(
            match_date__gte=today,
            match_date__lte=schedule_dates[-1],
            court__in=available_courts,
        ).select_related('coach').order_by('match_date', 'start_time')
    )

    schedule_rows = []
    for start_label, end_label in DASHBOARD_SCHEDULE_TIME_SLOTS:
        start_time = datetime.strptime(start_label, '%H:%M').time()
        end_time = datetime.strptime(end_label, '%H:%M').time()
        row = {
            'label': f'{start_label} - {end_label}',
            'slots': [],
        }

        for slot_date in schedule_dates:
            booked_entries = []
            for booking in bookings:
                if booking.date == slot_date and booking.start_time < end_time and booking.end_time > start_time:
                    booked_entries.append({
                        'court': booking.court,
                        'label': f'{booking.team_name} - {booking.purpose}',
                        'coach': booking.coach.get_full_name() or booking.coach.username,
                    })

            for game in games:
                if game.match_date == slot_date and game.start_time < end_time and game.end_time > start_time:
                    booked_entries.append({
                        'court': game.court or 'No court',
                        'label': f'{game.team_name} - {game.opponent}',
                        'coach': game.coach.get_full_name() or game.coach.username,
                    })

            booked_courts = {entry['court'] for entry in booked_entries}
            available_for_slot = [court for court in available_courts if court not in booked_courts]

            if not available_for_slot:
                status = 'full'
                availability_label = 'Full'
            elif len(available_for_slot) == len(available_courts):
                status = 'open'
                availability_label = f'{len(available_for_slot)} courts open'
            else:
                status = 'limited'
                availability_label = f'{len(available_for_slot)} courts open'

            tooltip_lines = [
                f'{slot_date.strftime("%A, %b %d")} | {start_label} - {end_label}',
                (
                    f'Available courts: {", ".join(available_for_slot)}'
                    if available_for_slot else
                    'Available courts: none'
                ),
            ]
            if booked_entries:
                tooltip_lines.append('Booked courts:')
                tooltip_lines.extend(
                    f"- {entry['court']}: {entry['label']} ({entry['coach']})"
                    for entry in booked_entries
                )
            else:
                tooltip_lines.append('No existing reservations in this slot.')

            row['slots'].append({
                'date': slot_date,
                'start_time': start_label,
                'end_time': end_label,
                'status': status,
                'availability_label': availability_label,
                'available_courts': available_for_slot,
                'booked_entries': booked_entries,
                'tooltip': '\n'.join(tooltip_lines),
            })

        schedule_rows.append(row)

    return {
        'dates': schedule_dates,
        'rows': schedule_rows,
        'available_courts': available_courts,
    }


def build_team_statistics(players_queryset, selected_team):
    players = list(players_queryset)
    total_players = len(players)
    active_players = sum(1 for player in players if player.status == 'Active')

    if total_players:
        player_ids = [player.id for player in players]
        match_totals = MatchStatistics.objects.filter(player_id__in=player_ids).aggregate(
            total_points=models.Sum('points_scored'),
            total_blocks=models.Sum('blocks'),
            total_aces=models.Sum('aces'),
            total_successful_serves=models.Sum('successful_serves'),
            total_serve_attempts=models.Sum('serve_attempts'),
            total_games=models.Count('id'),
            total_wins=models.Sum(models.Case(
                models.When(game_won=True, then=1),
                default=0,
                output_field=models.IntegerField(),
            )),
        )

        total_aces = match_totals['total_aces'] if match_totals['total_aces'] is not None else sum(player.total_aces for player in players)
        total_blocks = match_totals['total_blocks'] if match_totals['total_blocks'] is not None else sum(player.total_blocks for player in players)
        total_kills = match_totals['total_points'] if match_totals['total_points'] is not None else sum(player.total_kills for player in players)
        total_receptions = sum(player.total_receptions for player in players)
        total_digs = sum(player.total_digs for player in players)

        total_successful_serves = match_totals['total_successful_serves'] or 0
        total_serve_attempts = match_totals['total_serve_attempts'] or 0
        if total_serve_attempts:
            average_serve_percentage = round((total_successful_serves / total_serve_attempts) * 100, 2)
        else:
            average_serve_percentage = round(
                sum(float(player.serve_percentage) for player in players) / total_players,
                2,
            )

        total_games = match_totals['total_games'] or 0
        total_wins = match_totals['total_wins'] or 0
        if total_games:
            average_win_rate = round((total_wins / total_games) * 100, 2)
        else:
            average_win_rate = round(
                sum(float(player.win_rate) for player in players) / total_players,
                2,
            )
    else:
        total_aces = 0
        total_blocks = 0
        total_kills = 0
        total_receptions = 0
        total_digs = 0
        average_serve_percentage = 0
        average_win_rate = 0

    team_label = selected_team if selected_team != 'all' else 'All Teams'

    return {
        'team_label': team_label,
        'total_players': total_players,
        'active_players': active_players,
        'total_aces': total_aces,
        'total_blocks': total_blocks,
        'total_kills': total_kills,
        'total_receptions': total_receptions,
        'total_digs': total_digs,
        'average_serve_percentage': average_serve_percentage,
        'average_win_rate': average_win_rate,
    }

SMARTTRAIN_ATTENDANCE_WINDOW = 8
SMARTTRAIN_MATCH_WINDOW = 5


def build_player_attendance_analysis(player, attendance_window=SMARTTRAIN_ATTENDANCE_WINDOW):
    records = list(
        AttendanceRecord.objects.filter(player=player)
        .select_related('session')
        .order_by('-session__session_date', '-session__created_at')[:attendance_window]
    )
    tracked_days = len(records)
    present_count = sum(1 for record in records if record.status == 'Present')
    late_count = sum(1 for record in records if record.status == 'Late')
    excused_count = sum(1 for record in records if record.status == 'Excused')
    absent_count = sum(1 for record in records if record.status == 'Absent')
    attended_count = present_count + late_count
    consistency_rate = round((attended_count / tracked_days) * 100) if tracked_days else 0
    recent_days = [f"{record.session.session_date}: {record.status}" for record in records[:4]]

    if not tracked_days:
        consistency_label = 'No Data Yet'
        summary = 'SmartTrain does not have enough recent attendance history for this player yet.'
        focus_points = ['Start tracking each training and game day to measure consistency.']
    elif consistency_rate >= 90 and absent_count == 0:
        consistency_label = 'Highly Consistent'
        summary = 'Attendance habits are strong and support steady skill progression.'
        focus_points = ['Maintain the current routine and keep arriving ready for the first drill.']
    elif consistency_rate >= 75:
        consistency_label = 'Mostly Consistent'
        summary = 'Attendance is generally solid, but a few missed or late sessions are reducing rhythm.'
        focus_points = []
        if late_count:
            focus_points.append('Tighten pre-practice arrival habits to convert late check-ins into full attendance.')
        if absent_count or excused_count:
            focus_points.append('Protect key weekly sessions so technical repetitions stay steady.')
        if not focus_points:
            focus_points.append('Keep stacking full sessions to push consistency above 90%.')
    else:
        consistency_label = 'Needs Support'
        summary = 'Attendance inconsistency is likely slowing skill retention and team chemistry.'
        focus_points = [
            'Set a weekly attendance target and review blockers before each training cycle.',
            'Prioritize core team sessions so technical work is not fragmented.',
        ]
        if late_count:
            focus_points.append('Use a fixed pre-practice routine to reduce late arrivals.')

    return {
        'tracked_days': tracked_days,
        'present_count': present_count,
        'late_count': late_count,
        'excused_count': excused_count,
        'absent_count': absent_count,
        'consistency_rate': consistency_rate,
        'consistency_label': consistency_label,
        'summary': summary,
        'focus_points': focus_points,
        'recent_days': recent_days,
        'window_label': f'Last {tracked_days} tracked team dates' if tracked_days else f'Last {attendance_window} team dates',
    }


def build_team_attendance_overview(team_name, attendance_window=SMARTTRAIN_ATTENDANCE_WINDOW):
    team_players = list(VoleyPlayer.objects.filter(team_name=team_name).order_by('name'))
    player_analyses = [build_player_attendance_analysis(player, attendance_window) for player in team_players]
    measured_players = [analysis for analysis in player_analyses if analysis['tracked_days']]
    team_consistency = round(
        sum(analysis['consistency_rate'] for analysis in measured_players) / len(measured_players)
    ) if measured_players else 0
    at_risk_players = sum(
        1 for analysis in measured_players
        if analysis['consistency_rate'] < 75 or analysis['absent_count'] >= 2
    )
    return {
        'tracked_players': len(measured_players),
        'team_consistency': team_consistency,
        'at_risk_players': at_risk_players,
        'window_label': f'Average across each player\'s last {attendance_window} tracked team dates',
    }


def build_player_performance_analysis(player, match_window=SMARTTRAIN_MATCH_WINDOW):
    team_players = list(VoleyPlayer.objects.filter(team_name=player.team_name).order_by('name'))
    total_players = len(team_players) or 1
    team_average_serve = round(sum(float(item.serve_percentage) for item in team_players) / total_players, 1)
    team_average_kills = round(sum(item.total_kills for item in team_players) / total_players, 1)
    team_average_blocks = round(sum(item.total_blocks for item in team_players) / total_players, 1)
    team_average_receptions = round(sum(item.total_receptions for item in team_players) / total_players, 1)
    team_average_digs = round(sum(item.total_digs for item in team_players) / total_players, 1)
    team_average_service_aces = round(sum(item.service_aces for item in team_players) / total_players, 1)

    player_match_stats = list(
        MatchStatistics.objects.filter(player=player)
        .select_related('game')
        .order_by('-game__match_date', '-updated_at')[:match_window]
    )
    weakness_candidates = []
    player_position = player.position.lower()

    def add_weakness(title, current, benchmark, severity, recommendation):
        weakness_candidates.append({
            'title': title,
            'current': current,
            'benchmark': benchmark,
            'severity': severity,
            'recommendation': recommendation,
        })

    if float(player.serve_percentage) < max(70, team_average_serve - 2):
        add_weakness(
            'Serve Consistency',
            f'{player.serve_percentage}%',
            f'{team_average_serve}%',
            max(1, round(team_average_serve - float(player.serve_percentage), 1)),
            'Add 20 controlled serves per session focused on repeatable toss height and target zones.',
        )

    if player.total_kills < team_average_kills and player_position not in ['libero', 'defensive specialist', 'setter']:
        add_weakness(
            'Attack Output',
            str(player.total_kills),
            str(team_average_kills),
            round(team_average_kills - player.total_kills, 1),
            'Prioritize approach timing, contact height, and high-ball finishing under fatigue.',
        )

    if player.total_blocks < team_average_blocks and player_position in ['middle blocker', 'outside hitter', 'opposite']:
        add_weakness(
            'Net Defense',
            str(player.total_blocks),
            str(team_average_blocks),
            round(team_average_blocks - player.total_blocks, 1),
            'Reinforce first-step block footwork and reading the setter before committing.',
        )

    if player.total_receptions < team_average_receptions and player_position in ['libero', 'defensive specialist', 'outside hitter']:
        add_weakness(
            'First Contact Quality',
            str(player.total_receptions),
            str(team_average_receptions),
            round(team_average_receptions - player.total_receptions, 1),
            'Build reception stability through platform-angle reps and short-serve tracking.',
        )

    if player.total_digs < team_average_digs:
        add_weakness(
            'Floor Defense',
            str(player.total_digs),
            str(team_average_digs),
            round(team_average_digs - player.total_digs, 1),
            'Focus on reading hitter cues earlier and keeping the base low before contact.',
        )

    if player.service_aces < team_average_service_aces and player_position not in ['libero', 'defensive specialist']:
        add_weakness(
            'Service Pressure',
            str(player.service_aces),
            str(team_average_service_aces),
            round(team_average_service_aces - player.service_aces, 1),
            'Add serving routines that mix float accuracy with one aggressive pressure target per rotation.',
        )

    if player_match_stats:
        average_errors = round(sum(item.errors for item in player_match_stats) / len(player_match_stats), 1)
        if average_errors >= 3:
            add_weakness(
                'Decision Making Under Pressure',
                f'{average_errors} errors/game',
                '< 3 errors/game',
                round(average_errors - 2.5, 1),
                'Use simplified attack and set choices late in rallies to reduce unforced errors.',
            )

    weakness_candidates.sort(key=lambda item: item['severity'], reverse=True)
    weaknesses = weakness_candidates[:3]

    if not weaknesses:
        weaknesses = [{
            'title': 'Raise Strengths To Elite Level',
            'current': 'Stable performance',
            'benchmark': 'Team average met',
            'severity': 0,
            'recommendation': 'Shift focus to polishing execution speed and repeatability under match pressure.',
        }]

    summary = (
        f"SmartTrain compared {player.name}'s current performance to the {player.team_name} baseline "
        f"and highlighted the biggest growth opportunities."
    )

    return {
        'summary': summary,
        'weaknesses': weaknesses,
        'data_source': 'Match statistics and roster performance totals' if player_match_stats else 'Roster performance totals',
        'window_label': (
            f'Using the last {len(player_match_stats)} recorded matches plus roster totals'
            if player_match_stats else
            'Using current roster performance totals'
        ),
        'team_averages': {
            'serve': team_average_serve,
            'kills': team_average_kills,
            'blocks': team_average_blocks,
            'receptions': team_average_receptions,
            'digs': team_average_digs,
        },
    }


def generate_smarttrain_plan(player, attendance_analysis, performance_analysis):
    target_consistency = 95 if attendance_analysis['consistency_rate'] >= 85 else 85
    weakness_titles = [item['title'] for item in performance_analysis['weaknesses']]
    weakness_actions = [item['recommendation'] for item in performance_analysis['weaknesses']]

    lines = [
        f"{player.name} SmartTrain Plan",
        "",
        "1. Attendance Goal",
        f"Raise attendance consistency from {attendance_analysis['consistency_rate']}% to at least {target_consistency}% over the next four team dates.",
    ]

    for focus_point in attendance_analysis['focus_points'][:2]:
        lines.append(f"- {focus_point}")

    lines.extend([
        "",
        "2. Priority Performance Focus",
        f"Primary weaknesses: {', '.join(weakness_titles)}.",
    ])

    for action in weakness_actions:
        lines.append(f"- {action}")

    lines.extend([
        "",
        "3. Weekly Training Structure",
        "- Session A: technical reps on the top weakness before full-team drills.",
        "- Session B: pressure-based repetitions that connect the weakness to game speed.",
        "- Session C: review coach feedback, then repeat the correction under fatigue.",
        "",
        "4. Success Markers",
        f"- Attendance: full participation in the next 4 tracked dates.",
        f"- Performance: visible progress in {weakness_titles[0].lower()} within the next two match or training reviews.",
        "- Coach check-in: update the plan after the next evaluation cycle.",
    ])

    return '\n'.join(lines)


def format_attendance_summary(attendance_analysis):
    return (
        f"Consistency: {attendance_analysis['consistency_rate']}% | "
        f"Tracked Days: {attendance_analysis['tracked_days']} | "
        f"Late: {attendance_analysis['late_count']} | "
        f"Excused: {attendance_analysis['excused_count']} | "
        f"Absent: {attendance_analysis['absent_count']}"
    )


def format_performance_summary(performance_analysis):
    weakness_labels = ', '.join(item['title'] for item in performance_analysis['weaknesses'])
    return f"Data Source: {performance_analysis['data_source']} | Focus Areas: {weakness_labels}"


def build_player_injury_risk(player, reference_date=None):
    if reference_date is None:
        reference_date = timezone.localdate()

    lookback_start = reference_date - timedelta(days=13)
    recent_bookings = PracticeBooking.objects.filter(
        team_name=player.team_name,
        date__gte=lookback_start,
        date__lte=reference_date,
    ).count()
    recent_games = Game.objects.filter(
        team_name=player.team_name,
        match_date__gte=lookback_start,
        match_date__lte=reference_date,
        status='Scheduled',
    ).count()
    attendance_records = list(
        AttendanceRecord.objects.filter(
            player=player,
            session__session_date__gte=lookback_start,
            session__session_date__lte=reference_date,
        ).select_related('session')
    )

    late_count = sum(1 for record in attendance_records if record.status == 'Late')
    excused_count = sum(1 for record in attendance_records if record.status == 'Excused')
    absent_count = sum(1 for record in attendance_records if record.status == 'Absent')
    present_like_count = sum(1 for record in attendance_records if record.status in ['Present', 'Late'])
    workload_events = recent_bookings + recent_games + len(attendance_records)

    score = 0
    reasons = []

    if player.status == 'Injured':
        score += 5
        reasons.append('Player is already marked injured')

    if workload_events >= 10:
        score += 3
        reasons.append('Very heavy recent schedule')
    elif workload_events >= 7:
        score += 2
        reasons.append('Heavy recent schedule')
    elif workload_events >= 4:
        score += 1
        reasons.append('Moderate recent schedule')

    if late_count + excused_count >= 2:
        score += 1
        reasons.append('Recovery pattern shows late or excused sessions')

    if absent_count >= 1:
        score += 2
        reasons.append('Recent absence may indicate fatigue or discomfort')

    if present_like_count >= 5 and workload_events >= 7:
        score += 1
        reasons.append('High sustained participation without much rest')

    if score >= 5:
        level = 'Heavy'
        summary_key = 'heavy'
        accent_class = 'risk-high'
    elif score >= 3:
        level = 'Moderate'
        summary_key = 'moderate'
        accent_class = 'risk-moderate'
    else:
        level = 'Light'
        summary_key = 'light'
        accent_class = 'risk-low'

    if not reasons:
        reasons.append('No strong overload flags in the recent schedule')

    return {
        'level': level,
        'summary_key': summary_key,
        'accent_class': accent_class,
        'score': score,
        'workload_events': workload_events,
        'recent_bookings': recent_bookings,
        'recent_games': recent_games,
        'late_count': late_count,
        'excused_count': excused_count,
        'absent_count': absent_count,
        'present_like_count': present_like_count,
        'reason': reasons[0],
        'details': reasons,
    }


def build_injury_risk_summary(players_queryset):
    players = list(players_queryset)
    risk_cards = []
    summary = {
        'heavy': 0,
        'moderate': 0,
        'light': 0,
    }

    for player in players:
        risk = build_player_injury_risk(player)
        player.risk_indicator = risk
        risk_cards.append(player)
        summary[risk['summary_key']] += 1

    risk_cards.sort(key=lambda player: (-player.risk_indicator['score'], player.name))
    return summary, risk_cards


def build_statistics_report_lines(team_statistics, players_queryset):
    lines = [
        'VolleyMasters Statistics Report',
        f"Selection: {team_statistics['team_label']}",
        f"Total Players: {team_statistics['total_players']}",
        f"Active Players: {team_statistics['active_players']}",
        f"Team Aces: {team_statistics['total_aces']}",
        f"Team Blocks: {team_statistics['total_blocks']}",
        f"Team Kills: {team_statistics['total_kills']}",
        f"Team Receptions: {team_statistics['total_receptions']}",
        f"Team Digs: {team_statistics['total_digs']}",
        f"Average Serve Percentage: {team_statistics['average_serve_percentage']}%",
        f"Average Win Rate: {team_statistics['average_win_rate']}%",
        '',
        'Player Details',
    ]

    for player in players_queryset:
        lines.extend([
            f'Player: {player.name}',
            f'  Team: {player.team_name} | Status: {player.status} | Position: {player.position}',
            f'  Aces: {player.total_aces} | Blocks: {player.total_blocks} | Kills: {player.total_kills}',
            f'  Receptions: {player.total_receptions} | Digs: {player.total_digs} | Service Aces: {player.service_aces}',
            f'  Serve %: {player.serve_percentage} | Win Rate: {player.win_rate}',
            '',
        ])

    if len(lines) == 13:
        lines.append('No player statistics available for this selection.')

    return lines


def render_statistics_pdf(team_statistics, players_queryset):
    lines = build_statistics_report_lines(team_statistics, players_queryset)
    page_width = 1240
    page_height = 1754
    margin_x = 70
    margin_y = 70
    line_height = 30
    max_lines_per_page = (page_height - (margin_y * 2)) // line_height

    pages = []
    font = ImageFont.load_default()

    for start_index in range(0, len(lines), max_lines_per_page):
        page = Image.new('RGB', (page_width, page_height), 'white')
        draw = ImageDraw.Draw(page)
        y_position = margin_y

        for line in lines[start_index:start_index + max_lines_per_page]:
            draw.text((margin_x, y_position), line, fill='black', font=font)
            y_position += line_height

        pages.append(page)

    pdf_buffer = BytesIO()
    if pages:
        pages[0].save(pdf_buffer, format='PDF', resolution=100.0, save_all=True, append_images=pages[1:])
    else:
        empty_page = Image.new('RGB', (page_width, page_height), 'white')
        empty_page.save(pdf_buffer, format='PDF', resolution=100.0)

    return pdf_buffer.getvalue()


@login_required
@redirect_pending_users
def export_statistics_view(request):
    profile = ensure_profile(request.user)
    can_view_dashboard_filters = profile.role in ['Coach', 'Admin'] or request.user.is_staff or request.user.is_superuser
    if not can_view_dashboard_filters:
        raise PermissionDenied

    selected_team = request.GET.get('team', 'all')
    players_queryset = VoleyPlayer.objects.all().order_by('team_name', 'name')
    if selected_team != 'all':
        players_queryset = players_queryset.filter(team_name=selected_team)

    team_statistics = build_team_statistics(players_queryset, selected_team)
    filename_team = team_statistics['team_label'].replace(' ', '_')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename_team.lower()}_statistics_report.csv"'
    writer = csv.writer(response)

    writer.writerow(['Team Statistics Report'])
    writer.writerow(['Team', team_statistics['team_label']])
    writer.writerow([])
    writer.writerow(['Metric', 'Value'])
    writer.writerow(['Total Players', team_statistics['total_players']])
    writer.writerow(['Active Players', team_statistics['active_players']])
    writer.writerow(['Average Serve Percentage', team_statistics['average_serve_percentage']])
    writer.writerow(['Average Win Rate', team_statistics['average_win_rate']])
    writer.writerow(['Total Aces', team_statistics['total_aces']])
    writer.writerow(['Total Blocks', team_statistics['total_blocks']])
    writer.writerow(['Total Kills', team_statistics['total_kills']])
    writer.writerow(['Total Receptions', team_statistics['total_receptions']])
    writer.writerow(['Total Digs', team_statistics['total_digs']])
    writer.writerow([])
    writer.writerow([
        'Player',
        'Team',
        'Status',
        'Position',
        'Total Aces',
        'Total Blocks',
        'Total Kills',
        'Total Receptions',
        'Total Digs',
        'Service Aces',
        'Serve Percentage',
        'Win Rate',
    ])
    for player in players_queryset:
        writer.writerow([
            player.name,
            player.team_name,
            player.status,
            player.position,
            player.total_aces,
            player.total_blocks,
            player.total_kills,
            player.total_receptions,
            player.total_digs,
            player.service_aces,
            player.serve_percentage,
            player.win_rate,
        ])
    return response


def get_manageable_game(request, game_id):
    queryset = Game.objects.all()
    if not user_is_admin(request.user):
        queryset = queryset.filter(coach=request.user)
    return get_object_or_404(queryset, id=game_id)

def user_can_manage_booking(user, booking):
    return user_is_admin(user) or (user.is_authenticated and booking.coach_id == user.id)


def get_manageable_booking(request, booking_id):
    queryset = PracticeBooking.objects.all()
    if not user_is_admin(request.user):
        queryset = queryset.filter(coach=request.user)
    return get_object_or_404(queryset, id=booking_id)

def render_admin_panel(request, team_form=None, court_form=None):
    users = User.objects.order_by('username')
    for user_account in users:
        ensure_profile(user_account)

    context = {
        'admin_activity_logs': AdminActivityLog.objects.select_related('admin_user')[:12],
        'users': users,
        'teams': Team.objects.filter(is_archived=False).order_by('name'),
        'archived_teams': Team.objects.filter(is_archived=True).order_by('name'),
        'courts': Court.objects.all(),
        'team_form': team_form or TeamForm(prefix='team'),
        'court_form': court_form or CourtForm(prefix='court'),
        'role_choices': UserProfile.ROLE_CHOICES,
        'players': VoleyPlayer.objects.order_by('name'),
        'team_choices': VoleyPlayer.TEAM_CHOICES,
    }
    return render(request, 'myapp1/admin_panel.html', context)


def log_admin_activity(admin_user, action, target_type='', target_label='', details=''):
    if not admin_user.is_authenticated:
        return

    AdminActivityLog.objects.create(
        admin_user=admin_user,
        action=action,
        target_type=target_type,
        target_label=target_label,
        details=details,
    )


def create_announcement_notifications(announcement):
    # Notifications/email feature is disabled in this version.
    # Announcement creation still works normally, and replies are stored through AnnouncementReply.
    return


def get_safe_redirect(request, fallback_name='home'):
    redirect_to = request.POST.get('next') or request.GET.get('next')
    if redirect_to and url_has_allowed_host_and_scheme(
        redirect_to,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect_to
    return reverse(fallback_name)


def player_list(request):
    return redirect('players_roster')


@login_required
@redirect_pending_users
def add_player(request):
    if not user_is_coach(request.user):
        return redirect('dashboard')

    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm()
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Add Player'})



@login_required
@redirect_pending_users
def update_player(request, player_id):
    if not user_is_coach(request.user):
        return redirect('dashboard')

    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        form = VoleyPlayerForm(request.POST, instance=player)
        if form.is_valid():
            form.save()
            return redirect('players_roster')
    else:
        form = VoleyPlayerForm(instance=player)
    return render(request, 'myapp1/player_form.html', {'form': form, 'title': 'Update Player'})


@login_required
@redirect_pending_users
def update_player_statistics(request, player_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    player = get_object_or_404(VoleyPlayer, id=player_id)
    messages.info(request, 'Player statistics are updated through Match Statistics records.')
    return redirect(f"{reverse('dashboard')}?team={player.team_name}&player={player.id}")



@login_required
@redirect_pending_users
def player_stats_view(request, player_id):
    player = get_object_or_404(VoleyPlayer, id=player_id)

    if not user_can_view_player_stats(request.user, player):
        raise PermissionDenied

    performance_cards = [
        ('Total Aces', player.total_aces, 'Service pressure created'),
        ('Total Blocks', player.total_blocks, 'Front-row defensive stops'),
        ('Total Kills', player.total_kills, 'Points finished in attack'),
        ('Total Receptions', player.total_receptions, 'Successful first contacts'),
        ('Total Digs', player.total_digs, 'Back-row saves'),
        ('Service Aces', player.service_aces, 'Direct service winners'),
        ('Serve Percentage', f'{player.serve_percentage}%', 'Serving consistency'),
        ('Win Rate', f'{player.win_rate}%', 'Match success contribution'),
    ]
    # --- Performance Gap Detection ---
    match_stats_qs = MatchStatistics.objects.filter(player=player)
    team_averages = None
    if match_stats_qs.exists():
        team_stats = MatchStatistics.objects.filter(game__team_name=player.team_name)
        team_averages = {
            'points': team_stats.aggregate(avg=models.Avg('points_scored'))['avg'] or 0,
            'assists': team_stats.aggregate(avg=models.Avg('assists'))['avg'] or 0,
            'blocks': team_stats.aggregate(avg=models.Avg('blocks'))['avg'] or 0,
            'aces': team_stats.aggregate(avg=models.Avg('aces'))['avg'] or 0,
            'errors': team_stats.aggregate(avg=models.Avg('errors'))['avg'] or 0,
        }
    performance_gaps = get_player_performance_gaps(player, match_stats_qs, team_averages)
    # --- AI Insights Generation ---
    ai_insights = generate_ai_insights(player, match_stats_qs, team_averages)
    # --- End AI Insights ---
    return render(request, 'myapp1/player_stats.html', {
        'player': player,
        'performance_cards': performance_cards,
        'can_manage_player': user_is_coach(request.user),
        'can_manage_player_stats': user_is_coach(request.user),
        'performance_gaps': performance_gaps,
        'ai_insights': ai_insights,
    })


@login_required
@redirect_pending_users
def delete_player(request, player_id):
    if not user_is_coach(request.user):
        return redirect('dashboard')

    player = get_object_or_404(VoleyPlayer, id=player_id)
    if request.method == 'POST':
        player.delete()
        return redirect('players_roster')
    return render(request, 'myapp1/player_confirm_delete.html', {'player': player})


def home_view(request):
    if request.user.is_authenticated:
        ensure_profile(request.user)
        pending_redirect = get_pending_approval_redirect(request)
        if pending_redirect:
            return pending_redirect
    return render(request, 'myapp1/home.html')


def login_view(request):
    if request.user.is_authenticated:
        pending_redirect = get_pending_approval_redirect(request)
        if pending_redirect:
            return pending_redirect
        return redirect('home')

    if request.method == 'POST':
        form = EmailAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            ensure_profile(request.user)
            pending_redirect = get_pending_approval_redirect(request)
            if pending_redirect:
                return pending_redirect
            return redirect(get_safe_redirect(request, fallback_name='home'))
    else:
        form = EmailAuthenticationForm()

    return render(request, 'myapp1/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            UserProfile.objects.get_or_create(user=user, defaults={'role': 'Pending'})
            login(request, user)
            return redirect('pending_approval')
    else:
        form = SignUpForm()

    return render(request, 'myapp1/signup.html', {'form': form})


@login_required
def pending_approval_view(request):
    profile = ensure_profile(request.user)
    if user_is_admin(request.user) or profile.role != 'Pending':
        return redirect('home')

    return render(request, 'myapp1/pending_approval.html', {
        'profile': profile,
    })


def logout_view(request):
    logout(request)
    return redirect('home')


@login_required
@redirect_pending_users
def edit_profile_view(request):
    profile = ensure_profile(request.user)

    if request.method == 'POST':
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(request.POST, request.FILES, instance=profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            return redirect('home')
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=profile)

    return render(request, 'myapp1/edit_profile.html', {
        'profile': profile,
        'user_form': user_form,
        'profile_form': profile_form,
    })


@login_required
@redirect_pending_users
def players_roster_view(request):
    profile = ensure_profile(request.user)
    is_parent = profile.role == 'Parent'

    if not user_is_coach(request.user) and not is_parent:
        return redirect('dashboard')

    players = VoleyPlayer.objects.all().order_by('team_name', 'name')
    page_title = 'Players & Roster'
    page_subtitle = 'Manage player profiles and team rosters'
    can_manage_players = request.user.is_authenticated and user_is_coach(request.user)
    can_view_all_player_stats = can_manage_players

    if is_parent:
        if not profile.linked_player:
            players = VoleyPlayer.objects.none()
            page_title = 'My Child Team Roster'
            page_subtitle = 'Link your child to your profile to view their teammates.'
        else:
            players = players.filter(team_name=profile.linked_player.team_name)
            page_title = f'{profile.linked_player.team_name} Roster'
            page_subtitle = f"See {profile.linked_player.name}'s teammates and roles."

    linked_profiles = UserProfile.objects.select_related('user').filter(
        linked_player__isnull=False,
    )
    profile_map = {linked_profile.linked_player_id: linked_profile for linked_profile in linked_profiles}

    for player in players:
        player.can_view_stats = can_view_all_player_stats or profile.linked_player_id == player.id
        player.linked_profile = profile_map.get(player.id)
        player.avatar_initials = ''.join(
            part[0].upper()
            for part in player.name.split()
            if part
        )[:2] or 'P'

    return render(request, 'myapp1/players_roster.html', {
        'players': players,
        'page_title': page_title,
        'page_subtitle': page_subtitle,
        'can_manage_players': can_manage_players,
        'is_parent_roster': is_parent,
        'linked_player': profile.linked_player,
    })


@login_required
@redirect_pending_users
def admin_panel_view(request):
    if not user_is_admin(request.user):
        raise PermissionDenied

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_team':
            team_form = TeamForm(request.POST, prefix='team')
            court_form = CourtForm(prefix='court')

            if team_form.is_valid():
                team = team_form.save()
                log_admin_activity(
                    request.user,
                    'Created team',
                    'Team',
                    team.name,
                    team.description or 'No description provided.',
                )
                messages.success(request, 'Team created successfully.')
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

        if action == 'create_court':
            team_form = TeamForm(prefix='team')
            court_form = CourtForm(request.POST, prefix='court')

            if court_form.is_valid():
                court = court_form.save()
                log_admin_activity(
                    request.user,
                    'Created court',
                    'Court',
                    court.name,
                    f"Location: {court.location}",
                )
                messages.success(request, 'Court created successfully.')
                return redirect('admin_panel')

            return render_admin_panel(request, team_form=team_form, court_form=court_form)

    return render_admin_panel(request)


@login_required
@redirect_pending_users
def update_user_role_view(request, user_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    user_account = get_object_or_404(User, id=user_id)
    profile = ensure_profile(user_account)
    original_role = profile.role
    original_team_name = profile.team_name
    original_linked_player_id = profile.linked_player_id

    if request.method == 'POST':
        role = request.POST.get('role')
        linked_player_id = request.POST.get('linked_player')
        team_name = request.POST.get('team_name', '')

        valid_roles = {choice[0] for choice in UserProfile.ROLE_CHOICES}
        valid_teams = {choice[0] for choice in VoleyPlayer.TEAM_CHOICES}

        if role in valid_roles:
            profile.role = role

            if team_name in valid_teams or team_name == '':
                profile.team_name = team_name

            if linked_player_id:
                linked_player = VoleyPlayer.objects.filter(id=linked_player_id).first()
                profile.linked_player = linked_player
                if linked_player:
                    profile.team_name = linked_player.team_name
            else:
                profile.linked_player = None

            profile.save()

            if not user_account.is_superuser:
                user_account.is_staff = role == 'Admin'
                user_account.save(update_fields=['is_staff'])

            changes = []
            if original_role != profile.role:
                changes.append(f'Role: {original_role} -> {profile.role}')
            if original_team_name != profile.team_name:
                changes.append(f'Team: {original_team_name or "No team"} -> {profile.team_name or "No team"}')
            if original_linked_player_id != profile.linked_player_id:
                previous_player = VoleyPlayer.objects.filter(id=original_linked_player_id).first()
                previous_label = previous_player.name if previous_player else 'No linked player'
                current_label = profile.linked_player.name if profile.linked_player else 'No linked player'
                changes.append(f'Linked player: {previous_label} -> {current_label}')

            if changes:
                log_admin_activity(
                    request.user,
                    'Updated user access',
                    'User',
                    user_account.get_full_name() or user_account.username,
                    ' | '.join(changes),
                )

    return redirect('admin_panel')


@login_required
@redirect_pending_users
def assign_user_role(request, user_id):
    return update_user_role_view(request, user_id)


@login_required
@redirect_pending_users
def deactivate_user_view(request, user_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    user = get_object_or_404(User, id=user_id, is_active=True)

    if request.method == 'POST' and user != request.user:
        user.is_active = False
        user.save(update_fields=['is_active'])
        log_admin_activity(
            request.user,
            'Deactivated user',
            'User',
            user.get_full_name() or user.username,
            user.email or user.username,
        )
        messages.success(request, f'{user.get_full_name() or user.username} has been deactivated.')

    return redirect('admin_panel')


@login_required
@redirect_pending_users
def update_court_availability_view(request, court_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    court = get_object_or_404(Court, id=court_id)

    if request.method == 'POST':
        requested_value = request.POST.get('is_available', 'false')
        court.is_available = requested_value == 'true'
        court.save(update_fields=['is_available'])
        state = 'available' if court.is_available else 'unavailable'
        log_admin_activity(
            request.user,
            'Updated court availability',
            'Court',
            court.name,
            f'Marked {state}',
        )
        messages.success(request, f'{court.name} is now marked {state}.')

    return redirect('admin_panel')


@login_required
@redirect_pending_users
def attendance_view(request):
    if not user_is_coach(request.user):
        raise PermissionDenied

    can_manage_attendance = True
    session_form = AttendanceSessionForm()
    sessions = AttendanceSession.objects.select_related('coach').prefetch_related('records__player')
    team_choices = get_team_choices()

    for session in sessions:
        ensure_profile(session.coach)

    selected_session = None
    selected_session_id = request.GET.get('session')
    selected_team = request.GET.get('team', '')
    selected_date_value = request.GET.get('date', '')

    if selected_session_id:
        selected_session = get_object_or_404(
            AttendanceSession.objects.prefetch_related('records__player'),
            id=selected_session_id,
        )
        ensure_attendance_records(selected_session)
        selected_team = selected_session.team_name
        selected_date_value = selected_session.session_date.isoformat()

    if not selected_session and not selected_team and team_choices:
        selected_team = team_choices[0][0]

    date_choices = get_attendance_date_choices(selected_team)

    if not selected_session and selected_team and not selected_date_value and date_choices:
        selected_date_value = date_choices[0].isoformat()

    if not selected_session and selected_team and selected_date_value:
        try:
            selected_date = datetime.strptime(selected_date_value, '%Y-%m-%d').date()
        except ValueError:
            selected_date = None
        if selected_date:
            selected_session = get_or_create_attendance_session_for_team_date(
                request.user,
                selected_team,
                selected_date,
            )

    if not selected_session and sessions:
        selected_session = sessions[0]
        ensure_attendance_records(selected_session)
        selected_team = selected_session.team_name
        selected_date_value = selected_session.session_date.isoformat()
        date_choices = get_attendance_date_choices(selected_team)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_session':
            session_form = AttendanceSessionForm(request.POST)
            if session_form.is_valid():
                with transaction.atomic():
                    session = session_form.save(commit=False)
                    session.coach = request.user
                    session.save()
                    build_attendance_records(session)
                    log_admin_activity(
                        request.user,
                        'Created attendance session',
                        'AttendanceSession',
                        str(session),
                        f'{session.team_name} on {session.session_date}'
                    )
                return redirect(
                    f"{reverse('attendance')}?session={session.id}&team={session.team_name}&date={session.session_date.isoformat()}"
                )
        elif action == 'save_attendance':
            session = get_object_or_404(
                AttendanceSession.objects.prefetch_related('records__player'),
                id=request.POST.get('session_id'),
            )
            if not user_can_manage_attendance_session(request.user, session):
                raise PermissionDenied

            ensure_attendance_records(session)
            valid_statuses = {choice[0] for choice in AttendanceRecord.STATUS_CHOICES}
            with transaction.atomic():
                for record in session.records.all():
                    submitted_status = request.POST.get(f'attendance_{record.id}')
                    if submitted_status in valid_statuses:
                        record.status = submitted_status
                        record.save(update_fields=['status'])

            log_admin_activity(
                request.user,
                'Updated attendance records',
                'AttendanceSession',
                str(session),
                f'Attendance updated for {session.team_name} on {session.session_date}'
            )
            return redirect(
                f"{reverse('attendance')}?session={session.id}&team={session.team_name}&date={session.session_date.isoformat()}"
            )

    weekly_sessions = AttendanceSession.objects.prefetch_related('records').all()[:8]
    total_sessions = weekly_sessions.count()
    total_records = sum(session.records.count() for session in weekly_sessions)
    present_like_total = sum(
        session.records.filter(status__in=['Present', 'Late']).count()
        for session in weekly_sessions
    )
    late_total = sum(session.records.filter(status='Late').count() for session in weekly_sessions)
    excused_total = sum(session.records.filter(status='Excused').count() for session in weekly_sessions)
    average_attendance = round((present_like_total / total_records) * 100) if total_records else 0

    session_summaries = []
    filtered_sessions = sessions
    if selected_team:
        filtered_sessions = filtered_sessions.filter(team_name=selected_team)
    for session in filtered_sessions[:5]:
        session_records = session.records.all()
        record_count = len(session_records)
        if record_count:
            attendance_rate = round(
                (sum(1 for record in session_records if record.status in ['Present', 'Late']) / record_count) * 100
            )
        else:
            attendance_rate = 0
        session_summaries.append((session, attendance_rate))

    selected_records = selected_session.records.select_related('player') if selected_session else []
    can_manage_selected_session = bool(
        selected_session and user_can_manage_attendance_session(request.user, selected_session)
    )

    return render(request, 'myapp1/attendance.html', {
        'can_manage_attendance': can_manage_attendance,
        'can_manage_selected_session': can_manage_selected_session,
        'session_form': session_form,
        'sessions': sessions,
        'session_summaries': session_summaries,
        'selected_session': selected_session,
        'selected_records': selected_records,
        'attendance_status_choices': AttendanceRecord.STATUS_CHOICES,
        'team_choices': team_choices,
        'selected_team': selected_team,
        'date_choices': date_choices,
        'selected_date': selected_date_value,
        'stats': {
            'total_sessions': total_sessions,
            'average_attendance': average_attendance,
            'late_total': late_total,
            'excused_total': excused_total,
        },
    })

@login_required
@redirect_pending_users
def booking_view(request):
    profile = ensure_profile(request.user)
    can_create_booking = user_is_coach(request.user)
    is_read_only_booking = profile.role in ['Player', 'Parent']
    team_name_choices = get_team_choices()
    default_team_name = team_name_choices[0][0] if team_name_choices else ''
    recommended_team_name = request.GET.get('team_name') or default_team_name
    week_start = get_booking_calendar_week_start(request)
    week_end = week_start + timedelta(days=6)

    if request.method == 'POST':
        if not can_create_booking:
            raise PermissionDenied

        form = PracticeBookingForm(request.POST)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.coach = request.user
            booking.save()
            log_admin_activity(
                request.user,
                'Created booking',
                'PracticeBooking',
                str(booking),
                f'{booking.team_name} on {booking.date} from {booking.start_time} to {booking.end_time}'
            )
            booking_week_start = booking.date - timedelta(days=booking.date.weekday())
            return redirect(f"{reverse('booking')}?week_start={booking_week_start.isoformat()}")
    else:
        form = PracticeBookingForm(initial=get_booking_form_initial_data(request)) if can_create_booking else None

    booking_conflict_warning = get_booking_conflict_warning(form) if can_create_booking else ''

    bookings = PracticeBooking.objects.select_related('coach').filter(
        date__gte=week_start,
        date__lte=week_end,
    ).order_by('date', 'start_time')

    if is_read_only_booking:
        if profile.linked_player:
            bookings = bookings.filter(team_name=profile.linked_player.team_name)
        else:
            bookings = bookings.none()

    for booking in bookings:
        ensure_profile(booking.coach)

    manageable_booking_ids = {
        booking.id for booking in bookings if user_can_manage_booking(request.user, booking)
    }
    booking_recommendations = build_booking_recommendations(
        team_name=recommended_team_name if can_create_booking else '',
    ) if can_create_booking else []
    booking_calendar = build_booking_calendar(list(bookings), manageable_booking_ids, week_start)

    return render(request, 'myapp1/booking.html', {
        'form': form,
        'bookings': bookings,
        'booking_recommendations': booking_recommendations,
        'booking_calendar': booking_calendar,
        'profile': profile,
        'can_create_booking': can_create_booking,
        'is_read_only_booking': is_read_only_booking,
        'manageable_booking_ids': manageable_booking_ids,
        'booking_conflict_warning': booking_conflict_warning,
    })

@login_required
@redirect_pending_users
def edit_booking(request, booking_id):
    booking = get_object_or_404(PracticeBooking, id=booking_id)

    if not user_can_manage_booking(request.user, booking):
        raise PermissionDenied

    if request.method == 'POST':
        form = PracticeBookingForm(request.POST, instance=booking)
        if form.is_valid():
            updated_booking = form.save()
            log_admin_activity(
                request.user,
                'Updated booking',
                'PracticeBooking',
                str(updated_booking),
                f'{updated_booking.team_name} on {updated_booking.date} from {updated_booking.start_time} to {updated_booking.end_time}'
            )
            return redirect('booking')
    else:
        form = PracticeBookingForm(instance=booking)

    return render(request, 'myapp1/booking_form.html', {
        'form': form,
        'title': 'Edit Booking',
        'booking_conflict_warning': get_booking_conflict_warning(form),
    })


@login_required
@redirect_pending_users
def payments_view(request):
    is_admin_view = user_is_admin(request.user)
    is_parent_view = user_is_parent(request.user)

    if not is_admin_view and not is_parent_view:
        raise PermissionDenied

    profile = ensure_profile(request.user)
    if is_admin_view:
        selected_team = request.GET.get('team_name', '').strip()
        if request.method == 'POST':
            action = request.POST.get('action')
            selected_team = request.POST.get('team_name', '').strip()
            if action == 'admin_mark_paid':
                payment = get_object_or_404(Payment, id=request.POST.get('payment_id'))
                if not payment.is_paid:
                    payment.is_paid = True
                    payment.paid_at = timezone.now()
                    payment.payment_method = 'desk'
                    payment.save(update_fields=['is_paid', 'paid_at', 'payment_method'])

                redirect_url = reverse('payments')
                if selected_team:
                    redirect_url = f'{redirect_url}?team_name={selected_team}'
                return redirect(redirect_url)

        team_options = sorted(
            VoleyPlayer.objects.exclude(team_name='').values_list('team_name', flat=True).distinct()
        )
        payments = Payment.objects.select_related('player').all().order_by('-due_date', 'player__team_name', 'player__name')
        if selected_team:
            payments = payments.filter(player__team_name=selected_team)

        return render(request, 'myapp1/payments.html', {
            'profile': profile,
            'is_admin_view': True,
            'team_options': team_options,
            'selected_team': selected_team,
            'admin_payments': payments,
        })

    linked_player = profile.linked_player
    if not linked_player:
        raise PermissionDenied

    today = timezone.localdate()
    defaults = get_parent_payment_defaults(today)
    Payment.objects.get_or_create(
        player=linked_player,
        month=defaults['month'],
        defaults={
            'amount': defaults['amount'],
            'due_date': defaults['due_date'],
        },
    )

    payments = list(
        Payment.objects.filter(player=linked_player).order_by('-due_date', '-id')
    )
    current_payment = next((payment for payment in payments if not payment.is_paid), payments[0] if payments else None)

    if request.method == 'POST':
        payment_id = request.POST.get('payment_id')
        current_payment = get_object_or_404(Payment, id=payment_id, player=linked_player)

        if not current_payment.is_paid:
            selected_method = request.POST.get('payment_method', '').strip()
            valid_methods = {choice[0] for choice in Payment.PAYMENT_METHODS}
            if selected_method in valid_methods:
                current_payment.payment_method = selected_method
                current_payment.is_paid = True
                current_payment.paid_at = timezone.now()
                current_payment.save(update_fields=['payment_method', 'is_paid', 'paid_at'])
            else:
                messages.error(request, 'Select a payment method before completing the payment.')
                return redirect('payments')

        return redirect('payments')

    payments = list(
        Payment.objects.filter(player=linked_player).order_by('-due_date', '-id')
    )
    current_payment = next((payment for payment in payments if not payment.is_paid), payments[0] if payments else None)
    payment_history = [payment for payment in payments if current_payment is None or payment.id != current_payment.id]

    return render(request, 'myapp1/payments.html', {
        'profile': profile,
        'is_admin_view': False,
        'linked_player': linked_player,
        'current_payment': current_payment,
        'payment_history': payment_history,
        'payment_method_choices': Payment.PAYMENT_METHODS,
    })


@login_required
@redirect_pending_users
def notifications_view(request):
    return redirect('announcements')


@login_required
@redirect_pending_users
def mark_notification_read_view(request, notification_id):
    return redirect('announcements')


@login_required
@redirect_pending_users
def archive_team_view(request, team_id):
    if not user_is_admin(request.user):
        raise PermissionDenied

    team = get_object_or_404(Team, id=team_id, is_archived=False)

    if request.method == 'POST':
        team.is_archived = True
        team.save(update_fields=['is_archived'])
        log_admin_activity(
            request.user,
            'Archived team',
            'Team',
            team.name,
            team.description or 'No description provided.',
        )
        messages.success(request, f'{team.name} has been archived.')

    return redirect('admin_panel')

def announcements_view(request):
    pending_redirect = get_pending_approval_redirect(request)
    if pending_redirect:
        return pending_redirect

    can_create_announcement = request.user.is_authenticated and user_is_coach(request.user)

    selected_category = request.GET.get('category', '')

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')

        action = request.POST.get('action', 'create_announcement')

        if action == 'reply_announcement':
            announcement = get_object_or_404(
                Announcement,
                id=request.POST.get('announcement_id'),
                is_archived=False,
            )
            reply_message = request.POST.get('reply_message', '').strip()

            if reply_message:
                AnnouncementReply.objects.create(
                    announcement=announcement,
                    user=request.user,
                    message=reply_message,
                )
                AnnouncementRead.objects.get_or_create(
                    announcement=announcement,
                    user=request.user,
                )
                log_admin_activity(
                    request.user,
                    'Replied to announcement',
                    'Announcement',
                    announcement.title,
                    reply_message,
                )
                messages.success(request, 'Your reply was posted successfully.')
            else:
                messages.error(request, 'Please write a reply before submitting.')

            return redirect('announcements')

        if action == 'create_announcement':
            if not user_is_coach(request.user):
                raise PermissionDenied

        form = AnnouncementForm(request.POST)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.author = request.user
            announcement.save()
            messages.success(request, 'Announcement shared successfully.')
            return redirect('announcements')
    else:
        form = AnnouncementForm()

    announcements = list(Announcement.objects.filter(is_archived=False).select_related('author'))
    read_announcement_ids = set()

    if request.user.is_authenticated:
        Notification.objects.filter(
            user=request.user,
            is_read=False,
            related_announcement__isnull=False,
        ).update(is_read=True)

    if request.user.is_authenticated and announcements:
        read_announcement_ids = set(
            AnnouncementRead.objects.filter(
                user=request.user,
                announcement_id__in=[announcement.id for announcement in announcements],
            ).values_list('announcement_id', flat=True)
        )

    # Apply category filter if selected
    if selected_category:
        announcements = announcements.filter(category=selected_category)

    for announcement in announcements:
        ensure_profile(announcement.author)
        announcement.is_read_by_user = announcement.id in read_announcement_ids

    category_choices = Announcement.CATEGORY_CHOICES

    return render(request, 'myapp1/announcements.html', {
        'form': form,
        'announcements': announcements,
        'can_create_announcement': can_create_announcement,
        'selected_category': selected_category,
        'category_choices': category_choices,
    })

@login_required
@redirect_pending_users
def mark_announcement_read_view(request, announcement_id):
    announcement = get_object_or_404(
        Announcement,
        id=announcement_id,
        is_archived=False,
    )

    if request.method == 'POST':
        AnnouncementRead.objects.get_or_create(
            announcement=announcement,
            user=request.user,
        )

    return redirect('announcements')


@login_required
@redirect_pending_users
def edit_announcement_view(request, announcement_id):
    announcement = get_object_or_404(
        Announcement,
        id=announcement_id,
        author=request.user,
    )

    if request.method == 'POST':
        form = AnnouncementForm(request.POST, instance=announcement)
        if form.is_valid():
            updated_announcement = form.save()
            log_admin_activity(
                request.user,
                'Updated announcement',
                'Announcement',
                updated_announcement.title,
                updated_announcement.message,
            )
            messages.success(request, 'Announcement updated successfully.')
            return redirect('announcements')
    else:
        form = AnnouncementForm(instance=announcement)

    return render(request, 'myapp1/announcement_form.html', {
        'form': form,
        'announcement': announcement,
    })


@login_required
@redirect_pending_users
def archive_announcement_view(request, announcement_id):
    announcement = get_object_or_404(
        Announcement,
        id=announcement_id,
        author=request.user,
        is_archived=False,
    )

    if request.method == 'POST':
        announcement.is_archived = True
        announcement.save(update_fields=['is_archived'])
        log_admin_activity(
            request.user,
            'Archived announcement',
            'Announcement',
            announcement.title,
            announcement.message,
        )
        messages.success(request, 'Announcement archived.')

    return redirect('announcements')

@login_required
@redirect_pending_users
def chat_list_view(request):
    if not user_has_chat_access(request.user):
        raise PermissionDenied

    profile = ensure_profile(request.user)
    thread_cards = build_chat_thread_cards(request.user)
    selected_thread = None
    selected_thread_id = request.GET.get('thread')

    if selected_thread_id:
        selected_thread = next(
            (card['thread'] for card in thread_cards if str(card['thread'].id) == str(selected_thread_id)),
            None,
        )
    elif thread_cards:
        selected_thread = thread_cards[0]['thread']

    if request.method == 'POST':
        if selected_thread is None:
            raise PermissionDenied
        form = ChatMessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.thread = selected_thread
            message.sender = request.user
            message.save()
            return redirect(f"{reverse('chat_list')}?thread={selected_thread.id}")
    else:
        form = ChatMessageForm()

    selected_thread_messages = selected_thread.messages.all() if selected_thread else []
    can_view_team_chats = profile.role != 'Parent'
    team_thread_cards = [card for card in thread_cards if card['thread'].thread_type == 'team'] if can_view_team_chats else []
    direct_thread_cards = [card for card in thread_cards if card['thread'].thread_type == 'direct']
    parent_needs_player_link = profile.role == 'Parent' and not profile.linked_player

    return render(request, 'myapp1/chat_list.html', {
        'profile': profile,
        'can_view_team_chats': can_view_team_chats,
        'parent_needs_player_link': parent_needs_player_link,
        'team_thread_cards': team_thread_cards,
        'direct_thread_cards': direct_thread_cards,
        'selected_thread': selected_thread,
        'selected_thread_messages': selected_thread_messages,
        'form': form,
    })


@login_required
@redirect_pending_users
def chat_thread_view(request, thread_id):
    if not user_has_chat_access(request.user):
        raise PermissionDenied
    thread = get_object_or_404(ChatThread.objects.prefetch_related('messages__sender', 'participants'), id=thread_id)
    if not user_can_access_chat_thread(request.user, thread):
        raise PermissionDenied
    return redirect(f"{reverse('chat_list')}?thread={thread.id}")


@login_required
@redirect_pending_users
def announcement_reply_chat_view(request, announcement_id):
    if not user_has_chat_access(request.user):
        raise PermissionDenied

    announcement = get_object_or_404(Announcement, id=announcement_id, is_archived=False)
    if announcement.author_id == request.user.id:
        return redirect('announcements')

    try:
        thread = get_or_create_direct_chat_thread(request.user, announcement.author, related_announcement=announcement)
    except PermissionDenied:
        messages.info(request, 'Direct reply is not available for this announcement.')
        return redirect('announcements')

    return redirect(f"{reverse('chat_list')}?thread={thread.id}")


def build_attendance_dashboard_insights(selected_team='all'):
    sessions = AttendanceSession.objects.prefetch_related('records__player').order_by('-session_date')

    if selected_team and selected_team != 'all':
        sessions = sessions.filter(team_name=selected_team)

    total_records = AttendanceRecord.objects.filter(session__in=sessions)

    total_count = total_records.count()
    present_count = total_records.filter(status='Present').count()
    late_count = total_records.filter(status='Late').count()
    absent_count = total_records.filter(status='Absent').count()
    excused_count = total_records.filter(status='Excused').count()

    attended_count = present_count + late_count

    if total_count:
        attendance_rate = round((attended_count / total_count) * 100)
    else:
        attendance_rate = 0

    return {
        'attendance_rate': attendance_rate,
        'total_records': total_count,
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'excused_count': excused_count,
        'attended_count': attended_count,
    }

@login_required
@redirect_pending_users
def dashboard_view(request):
    profile = ensure_profile(request.user)
    upcoming_games = Game.objects.select_related('coach').prefetch_related('lineup_entries__player').filter(
        match_date__gte=timezone.localdate()
    ).order_by('match_date', 'start_time', 'team_name', 'opponent')
    game_form = GameForm() if request.user.is_authenticated and user_is_coach(request.user) else None
    schedule_calendar = build_dashboard_schedule_calendar() if request.user.is_authenticated and user_is_coach(request.user) else None

    can_view_dashboard_filters = profile.role in ['Coach', 'Admin'] or request.user.is_staff or request.user.is_superuser
    is_individual_dashboard = profile.role in ['Player', 'Parent']

    team_choices = get_team_choices()
    selected_team = request.GET.get('team', 'all')
    selected_player_id = request.GET.get('player')

    players_queryset = VoleyPlayer.objects.all().order_by('name')
    if selected_team != 'all':
        players_queryset = players_queryset.filter(team_name=selected_team)

    team_stats_players_queryset = VoleyPlayer.objects.all()
    if selected_team != 'all':
        team_stats_players_queryset = team_stats_players_queryset.filter(team_name=selected_team)

    team_statistics = (
        build_team_statistics(team_stats_players_queryset, selected_team)
        if can_view_dashboard_filters
        else None
    )
    attendance_dashboard_insights = (
        build_attendance_dashboard_insights(selected_team)
        if can_view_dashboard_filters
        else None
    )

    if can_view_dashboard_filters:
        if selected_player_id:
            selected_player = players_queryset.filter(id=selected_player_id).first()
        else:
            selected_player = players_queryset.first()
    else:
        selected_player = profile.linked_player

    if is_individual_dashboard:
        if profile.linked_player:
            games = upcoming_games.filter(team_name=profile.linked_player.team_name)
        else:
            games = upcoming_games.none()
    elif selected_team != 'all':
        games = upcoming_games.filter(team_name=selected_team)
    else:
        games = upcoming_games

    manageable_game_ids = {
        game.id for game in games if user_can_manage_game(request.user, game)
    }

    if selected_player:
        match_totals = MatchStatistics.objects.filter(player=selected_player).aggregate(
            total_points=models.Sum('points_scored'),
            total_assists=models.Sum('assists'),
            total_blocks=models.Sum('blocks'),
            total_aces=models.Sum('aces'),
            total_errors=models.Sum('errors'),
            total_successful_serves=models.Sum('successful_serves'),
            total_serve_attempts=models.Sum('serve_attempts'),
            total_games=models.Count('id'),
            total_wins=models.Sum(models.Case(
                models.When(game_won=True, then=1),
                default=0,
                output_field=models.IntegerField(),
            )),
        )

        total_successful_serves = match_totals['total_successful_serves'] or 0
        total_serve_attempts = match_totals['total_serve_attempts'] or 0
        if total_serve_attempts:
            serve_percentage = round((total_successful_serves / total_serve_attempts) * 100, 2)
        else:
            serve_percentage = selected_player.serve_percentage

        total_games = match_totals['total_games'] or 0
        total_wins = match_totals['total_wins'] or 0
        if total_games:
            win_rate = round((total_wins / total_games) * 100, 2)
        else:
            win_rate = selected_player.win_rate

        dashboard_stats = {
            'total_aces': match_totals['total_aces'] if match_totals['total_aces'] is not None else selected_player.total_aces,
            'total_blocks': match_totals['total_blocks'] if match_totals['total_blocks'] is not None else selected_player.total_blocks,
            'serve_percentage': serve_percentage,
            'win_rate': win_rate,
            'total_kills': match_totals['total_points'] if match_totals['total_points'] is not None else selected_player.total_kills,
            'total_receptions': selected_player.total_receptions,
            'total_digs': selected_player.total_digs,
            'service_aces': match_totals['total_aces'] if match_totals['total_aces'] is not None else selected_player.service_aces,
            'player_name': selected_player.name,
            'player_position': selected_player.position,
        }
    else:

        dashboard_stats = {
            'total_aces': 0,
            'total_blocks': 0,
            'serve_percentage': 0,
            'win_rate': 0,
            'total_kills': 0,
            'total_receptions': 0,
            'total_digs': 0,
            'service_aces': 0,
            'player_name': 'No player linked',
            'player_position': '',
        }

    if request.method == 'POST':
        if not user_is_coach(request.user):
            raise PermissionDenied

        action = request.POST.get('action')
        if action == 'create_game':
            game_form = GameForm(request.POST)
            if game_form.is_valid():
                with transaction.atomic():
                    game = game_form.save(commit=False)
                    game.coach = request.user
                    game.save()
                    build_game_lineup(game)
                    log_admin_activity(
                        request.user,
                        'Created game',
                        'Game',
                        f'{game.team_name} vs {game.opponent}',
                        f'{game.match_date} from {game.start_time} to {game.end_time}'
                    )
                messages.success(request, 'Game created successfully.')
                return redirect('dashboard')

    match_stats_qs = None
    team_averages = None
    if selected_player:
        match_stats_qs = MatchStatistics.objects.filter(player=selected_player)
        if match_stats_qs.exists():
            team_stats = MatchStatistics.objects.filter(game__team_name=selected_player.team_name)
            team_averages = {
                'points': team_stats.aggregate(avg=models.Avg('points_scored'))['avg'] or 0,
                'assists': team_stats.aggregate(avg=models.Avg('assists'))['avg'] or 0,
                'blocks': team_stats.aggregate(avg=models.Avg('blocks'))['avg'] or 0,
                'aces': team_stats.aggregate(avg=models.Avg('aces'))['avg'] or 0,
                'errors': team_stats.aggregate(avg=models.Avg('errors'))['avg'] or 0,
            }
        else:
            match_stats_qs = None

    performance_gaps = get_player_performance_gaps(selected_player, match_stats_qs, team_averages) if selected_player else []

    selected_schedule_slot = None
    if game_form:
        selected_match_date = game_form.data.get('match_date') or game_form.initial.get('match_date')
        selected_start_time = game_form.data.get('start_time') or game_form.initial.get('start_time')
        selected_end_time = game_form.data.get('end_time') or game_form.initial.get('end_time')
        selected_court = game_form.data.get('court') or game_form.initial.get('court')
        if selected_match_date and selected_start_time and selected_end_time:
            selected_schedule_slot = {
                'match_date': selected_match_date,
                'start_time': selected_start_time,
                'end_time': selected_end_time,
                'court': selected_court,
            }

    return render(request, 'myapp1/dashboard.html', {
        'games': games,
        'game_form': game_form,
        'schedule_calendar': schedule_calendar,
        'selected_schedule_slot': selected_schedule_slot,
        'profile': profile,
        'can_manage_games': request.user.is_authenticated and user_is_coach(request.user),
        'manageable_game_ids': manageable_game_ids,
        'can_view_dashboard_filters': can_view_dashboard_filters,
        'is_individual_dashboard': is_individual_dashboard,
        'team_choices': team_choices,
        'selected_team': selected_team,
        'player_choices': players_queryset,
        'selected_player_id': str(selected_player_id) if selected_player_id else '',
        'dashboard_stats': dashboard_stats,
        'can_manage_selected_player_stats': request.user.is_authenticated and user_is_coach(request.user) and selected_player is not None,
        'team_statistics': team_statistics,
        'attendance_dashboard_insights': attendance_dashboard_insights,
        'performance_gaps': performance_gaps,
    })

@login_required
@redirect_pending_users
def cancel_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        game.status = 'Cancelled'
        game.save(update_fields=['status'])
        log_admin_activity(
            request.user,
            'Cancelled game',
            'Game',
            f'{game.team_name} vs {game.opponent}',
            f'{game.match_date} at {game.start_time}'
        )
        messages.success(request, 'Game cancelled successfully.')

    return redirect('dashboard')


@login_required
@redirect_pending_users
def delete_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        game_label = f'{game.team_name} vs {game.opponent}'
        game_details = f'{game.match_date} at {game.start_time}'
        game.delete()
        log_admin_activity(
            request.user,
            'Deleted game',
            'Game',
            game_label,
            game_details
        )
        messages.success(request, 'Game deleted successfully.')

    return redirect('dashboard')


@login_required
@redirect_pending_users
def edit_game_view(request, game_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    game = get_manageable_game(request, game_id)

    if request.method == 'POST':
        form = GameForm(request.POST, instance=game)
        if form.is_valid():
            with transaction.atomic():
                updated_game = form.save()
                build_game_lineup(updated_game)
                log_admin_activity(
                    request.user,
                    'Updated game',
                    'Game',
                    f'{updated_game.team_name} vs {updated_game.opponent}',
                    f'{updated_game.match_date} from {updated_game.start_time} to {updated_game.end_time}'
                )
            messages.success(request, 'Game details updated successfully.')
            return redirect('dashboard')
    else:
        form = GameForm(instance=game)

    return render(request, 'myapp1/game_form.html', {
        'form': form,
        'game': game,
        'title': 'Edit Game Details',
        'submit_label': 'Save Game Details',
    })


@login_required
@redirect_pending_users
def game_lineup_view(request, game_id):
    game = get_object_or_404(Game.objects.select_related('coach'), id=game_id)
    lineup_entries = game.lineup_entries.select_related('player')
    can_manage_stats = user_can_manage_game(request.user, game)

    if not can_manage_stats:
        return redirect(f"{reverse('court_visualization')}?game={game.id}")

    if request.method == 'POST':
        stat_field_names = [
            'match_aces',
            'match_blocks',
            'match_kills',
            'match_receptions',
            'match_digs',
            'match_service_aces',
        ]
        action = request.POST.get('action', 'save_stats')

        for entry in lineup_entries:
            for field_name in stat_field_names:
                if action == 'clear_stats':
                    setattr(entry, field_name, 0)
                else:
                    submitted_value = request.POST.get(f'{field_name}_{entry.id}', '0')
                    setattr(entry, field_name, int(submitted_value) if submitted_value.isdigit() else 0)

            entry.save(update_fields=stat_field_names)

        if action == 'clear_stats':
            messages.success(request, 'Match statistics cleared successfully.')
        else:
            messages.success(request, 'Match statistics updated successfully.')
        return redirect('game_lineup', game_id=game.id)

    return render(request, 'myapp1/game_lineup.html', {
        'game': game,
        'lineup_entries': lineup_entries,
        'can_manage_stats': can_manage_stats,
    })


@login_required
@redirect_pending_users
def court_visualization_view(request):
    profile = ensure_profile(request.user)
    can_manage_lineup = user_is_coach(request.user)
    demo_mode = False

    all_games = Game.objects.prefetch_related('lineup_entries__player').order_by(
        'team_name', 'match_date', 'start_time'
    )

    if profile.role in ['Player', 'Parent'] and profile.linked_player:
        all_games = all_games.filter(team_name=profile.linked_player.team_name)

    team_choices = sorted(set(all_games.values_list('team_name', flat=True)))

    if not team_choices:
        demo_mode = True
        team_choices = ['Varsity A']
        selected_team = request.GET.get('team', 'Varsity A')

        date_choices = ['2026-02-20']
        selected_date = request.GET.get('date', '2026-02-20')

        selected_game = SimpleNamespace(
            id='demo',
            team_name='Varsity A',
            opponent='Opponent',
            match_date='2026-02-20',
        )

        demo_players = [
            {'jersey': '12', 'name': 'Mark Garcia', 'position': 'Outside Hitter'},
            {'jersey': '7', 'name': 'Sarah Johnson', 'position': 'Setter'},
            {'jersey': '8', 'name': 'Emile Chen', 'position': 'Libero'},
            {'jersey': '23', 'name': 'Ashley Williams', 'position': 'Middle Blocker'},
            {'jersey': '21', 'name': 'Sami Martinez', 'position': 'Setter'},
            {'jersey': '3', 'name': 'Olivia Brown', 'position': 'Outside Hitter'},
            {'jersey': '15', 'name': 'Nina Carter', 'position': 'Opposite'},
            {'jersey': '18', 'name': 'Leah Adams', 'position': 'Defensive Specialist'},
        ]

        demo_opponent_players = [
            {'jersey': '11', 'name': 'Lina Cooper', 'position': 'Setter'},
            {'jersey': '4', 'name': 'Maya Brooks', 'position': 'Outside Hitter'},
            {'jersey': '9', 'name': 'Tara Reed', 'position': 'Libero'},
            {'jersey': '18', 'name': 'Nora Bell', 'position': 'Middle Blocker'},
            {'jersey': '2', 'name': 'Zoe Ward', 'position': 'Opposite'},
            {'jersey': '15', 'name': 'Ella Price', 'position': 'Outside Hitter'},
        ]

        lineup_entries = []
        for index, player_data in enumerate(demo_players, start=1):
            default_x, default_y = get_default_formation_coordinates(index)
            lineup_entries.append(
                SimpleNamespace(
                    id=index,
                    jersey_snapshot=player_data['jersey'],
                    assigned_position=player_data['position'],
                    display_order=index,
                    formation_x=default_x,
                    formation_y=default_y,
                    player=SimpleNamespace(
                        name=player_data['name'],
                        position=player_data['position'],
                        jersey_number=player_data['jersey'],
                    ),
                )
            )

        opponent_entries = []
        for index, player_data in enumerate(demo_opponent_players, start=1):
            default_x, default_y = get_opponent_formation_coordinates(index)
            opponent_entries.append(
                SimpleNamespace(
                    id=f"opp-{index}",
                    jersey_snapshot=player_data['jersey'],
                    assigned_position=player_data['position'],
                    display_order=index,
                    formation_x=default_x,
                    formation_y=default_y,
                    player=SimpleNamespace(
                        name=player_data['name'],
                        position=player_data['position'],
                        jersey_number=player_data['jersey'],
                    ),
                )
            )

        active_starters = lineup_entries[:6]
        team_slots = build_court_slots(active_starters)
        opponent_slots = build_court_slots(opponent_entries, opponent=True)

        return render(request, 'myapp1/court_visualization.html', {
            'profile': profile,
            'can_manage_lineup': can_manage_lineup,
            'team_choices': team_choices,
            'selected_team': selected_team,
            'date_choices': date_choices,
            'selected_date': selected_date,
            'selected_game': selected_game,
            'lineup_entries': lineup_entries,
            'active_starters': active_starters,
            'team_slots': team_slots,
            'demo_mode': demo_mode,
            'opponent_entries': opponent_entries,
            'opponent_slots': opponent_slots,
        })

    requested_game_id = request.GET.get('game')
    selected_game = None
    if requested_game_id:
        selected_game = all_games.filter(id=requested_game_id).first()

    selected_team = request.GET.get('team')
    if selected_game:
        selected_team = selected_game.team_name
    elif not selected_team and team_choices:
        selected_team = team_choices[0]

    games_for_team = all_games.filter(team_name=selected_team) if selected_team else all_games.none()

    date_choices = []
    seen_dates = set()
    for game in games_for_team:
        date_str = game.match_date.isoformat()
        if date_str not in seen_dates:
            date_choices.append(date_str)
            seen_dates.add(date_str)

    selected_date = request.GET.get('date')
    if selected_game:
        selected_date = selected_game.match_date.isoformat()
    elif not selected_date and date_choices:
        selected_date = date_choices[0]

    if not selected_game and selected_team and selected_date:
        selected_game = games_for_team.filter(match_date=selected_date).order_by('start_time').first()

    if request.method == 'POST':
        if not can_manage_lineup:
            raise PermissionDenied

        game = get_manageable_game(request, request.POST.get('game_id'))
        updated_entries = []

        for entry in game.lineup_entries.select_related('player'):
            assigned_position = request.POST.get(f'position_{entry.id}')
            formation_x = request.POST.get(f'formation_x_{entry.id}')
            formation_y = request.POST.get(f'formation_y_{entry.id}')

            if assigned_position:
                entry.assigned_position = assigned_position

            if formation_x and formation_x.isdigit():
                entry.formation_x = min(max(int(formation_x), 6), 94)

            if formation_y and formation_y.isdigit():
                entry.formation_y = min(max(int(formation_y), TEAM_HALF_TOP_BOUNDARY), TEAM_HALF_BOTTOM_BOUNDARY)

            updated_entries.append({
                'id': entry.id,
                'name': entry.player.name,
                'assigned_position': entry.assigned_position,
                'display_order': entry.display_order,
                'formation_x': entry.formation_x,
                'formation_y': entry.formation_y,
            })

        starter_entries = sorted(
            [item for item in updated_entries if item['display_order'] <= 6],
            key=lambda item: (
                get_lineup_position_priority(item['assigned_position'], item['display_order']),
                item['display_order'],
                item['name'],
            ),
        )
        bench_entries = sorted(
            [item for item in updated_entries if item['display_order'] > 6],
            key=lambda item: (item['display_order'], item['name']),
        )

        reordered_entries = []
        for new_order, entry_data in enumerate(starter_entries + bench_entries, start=1):
            entry_data['display_order'] = new_order
            entry_data['formation_x'], entry_data['formation_y'] = get_default_formation_coordinates(new_order)
            reordered_entries.append(entry_data)

        active_entries = reordered_entries[:6]
        overlapping_entries = lineup_positions_overlap(active_entries)
        if overlapping_entries:
            first_entry, second_entry = overlapping_entries
            messages.error(
                request,
                f"{first_entry['name']} overlaps with {second_entry['name']}. Move them farther apart before saving.",
            )
            return redirect(
                f"{reverse('court_visualization')}?team={game.team_name}&date={game.match_date.isoformat()}"
            )

        for entry in game.lineup_entries.select_related('player'):
            entry_data = next(item for item in reordered_entries if item['id'] == entry.id)
            entry.assigned_position = entry_data['assigned_position']
            entry.display_order = entry_data['display_order']
            entry.formation_x = entry_data['formation_x']
            entry.formation_y = entry_data['formation_y']
            entry.save(update_fields=['assigned_position', 'display_order', 'formation_x', 'formation_y'])

        messages.success(request, 'Lineup updated successfully.')
        return redirect(
            f"{reverse('court_visualization')}?team={game.team_name}&date={game.match_date.isoformat()}"
        )

    lineup_entries = []
    active_starters = []
    opponent_entries = []
    team_slots = build_court_slots([])
    opponent_slots = build_court_slots([], opponent=True)

    if selected_game:
        lineup_entries = list(
            selected_game.lineup_entries.select_related('player').order_by('display_order', 'player__name')
        )
        normalized_entry_ids = []
        for entry in lineup_entries:
            if not entry.formation_x or not entry.formation_y:
                entry.formation_x, entry.formation_y = get_default_formation_coordinates(entry.display_order)
                normalized_entry_ids.append(entry.id)
            else:
                normalized_x, normalized_y = normalize_team_half_coordinates(entry.formation_x, entry.formation_y)
                if entry.formation_x != normalized_x or entry.formation_y != normalized_y:
                    entry.formation_x = normalized_x
                    entry.formation_y = normalized_y
                    normalized_entry_ids.append(entry.id)
        if normalized_entry_ids:
            for entry in lineup_entries:
                if entry.id in normalized_entry_ids:
                    entry.save(update_fields=['formation_x', 'formation_y'])
        active_starters = lineup_entries[:6]
        overlapping_starters = lineup_positions_overlap([
            {
                'entry_id': entry.id,
                'formation_x': entry.formation_x,
                'formation_y': entry.formation_y,
                'name': entry.player.name,
            }
            for entry in active_starters
        ])
        if overlapping_starters:
            for entry in active_starters:
                entry.formation_x, entry.formation_y = get_default_formation_coordinates(entry.display_order)
                entry.save(update_fields=['formation_x', 'formation_y'])
        team_slots = build_court_slots(active_starters)
        opponent_entries = build_demo_opponent_entries(selected_game)
        opponent_slots = build_court_slots(opponent_entries, opponent=True)

    return render(request, 'myapp1/court_visualization.html', {
        'profile': profile,
        'can_manage_lineup': can_manage_lineup,
        'team_choices': team_choices,
        'selected_team': selected_team or '',
        'date_choices': date_choices,
        'selected_date': selected_date or '',
        'selected_game': selected_game,
        'lineup_entries': lineup_entries,
        'active_starters': active_starters,
        'team_slots': team_slots,
        'demo_mode': demo_mode,
        'opponent_entries': opponent_entries,
        'opponent_slots': opponent_slots,
    })


def update_player_totals_from_match_statistics(player):
    totals = MatchStatistics.objects.filter(player=player).aggregate(
        total_points=models.Sum('points_scored'),
        total_blocks=models.Sum('blocks'),
        total_aces=models.Sum('aces'),
        total_successful_serves=models.Sum('successful_serves'),
        total_serve_attempts=models.Sum('serve_attempts'),
        total_games=models.Count('id'),
        total_wins=models.Sum(models.Case(
            models.When(game_won=True, then=1),
            default=0,
            output_field=models.IntegerField(),
        )),
    )

    player.total_kills = totals['total_points'] or 0
    player.total_blocks = totals['total_blocks'] or 0
    player.total_aces = totals['total_aces'] or 0
    player.service_aces = totals['total_aces'] or 0

    total_successful_serves = totals['total_successful_serves'] or 0
    total_serve_attempts = totals['total_serve_attempts'] or 0
    if total_serve_attempts:
        player.serve_percentage = round((total_successful_serves / total_serve_attempts) * 100, 2)
    else:
        player.serve_percentage = 0

    total_games = totals['total_games'] or 0
    total_wins = totals['total_wins'] or 0
    if total_games:
        player.win_rate = round((total_wins / total_games) * 100, 2)
    else:
        player.win_rate = 0

    player.save(update_fields=[
        'total_kills',
        'total_blocks',
        'total_aces',
        'service_aces',
        'serve_percentage',
        'win_rate',
    ])

@login_required
@redirect_pending_users
def match_statistics_view(request):
    """View to create or edit match statistics for a player."""
    if not user_is_coach(request.user):
        raise PermissionDenied

    stats_id = request.GET.get('id')
    stats_obj = None
    old_player = None

    if stats_id:
        stats_obj = get_object_or_404(MatchStatistics, id=stats_id)
        old_player = stats_obj.player

    if request.method == 'POST':
        form = MatchStatisticsForm(request.POST, instance=stats_obj)
        if form.is_valid():
            stats = form.save()
            update_player_totals_from_match_statistics(stats.player)

            if old_player and old_player.id != stats.player.id:
                update_player_totals_from_match_statistics(old_player)

            serve_percentage = stats.serve_percentage()
            log_admin_activity(
                request.user,
                'Saved match statistics',
                'MatchStatistics',
                f'{stats.player.name} - {stats.game}',
                (
                    f'Points: {stats.points_scored}, Assists: {stats.assists}, '
                    f'Blocks: {stats.blocks}, Aces: {stats.aces}, Errors: {stats.errors}, '
                    f'Serves: {stats.successful_serves}/{stats.serve_attempts} '
                    f'({serve_percentage}%), Won: {"Yes" if stats.game_won else "No"}'
                )
            )

            messages.success(request, 'Match statistics saved successfully.')
            return redirect('match_statistics_list')
    else:
        form = MatchStatisticsForm(instance=stats_obj)

    return render(request, 'myapp1/match_statistics_form.html', {
        'form': form,
        'stats_obj': stats_obj,
    })

@login_required
@redirect_pending_users
def match_statistics_list_view(request):
    """View to list all match statistics."""
    if not user_is_coach(request.user):
        raise PermissionDenied

    # Filter by player or game if specified
    player_id = request.GET.get('player')
    game_id = request.GET.get('game')

    stats_queryset = MatchStatistics.objects.select_related('player', 'game')

    if player_id:
        stats_queryset = stats_queryset.filter(player_id=player_id)
    if game_id:
        stats_queryset = stats_queryset.filter(game_id=game_id)

    # Get filter options
    players = VoleyPlayer.objects.all().order_by('name')
    games = Game.objects.all().order_by('-match_date', '-start_time')

    return render(request, 'myapp1/match_statistics_list.html', {
        'stats_list': stats_queryset,
        'players': players,
        'games': games,
        'selected_player': player_id,
        'selected_game': game_id,
    })


# --- Performance Gap Detection Utilities ---
def get_player_performance_gaps(player, match_stats_qs=None, team_averages=None):
    """
    Returns a list of performance gap messages for a player based on thresholds or team averages.
    Uses both VoleyPlayer summary and MatchStatistics if available.
    """
    gaps = []
    # Use match stats if available, else fallback to player summary
    if match_stats_qs is not None and match_stats_qs.exists():
        # Aggregate over all matches
        total_matches = match_stats_qs.count()
        avg_points = match_stats_qs.aggregate(avg=models.Avg('points_scored'))['avg'] or 0
        avg_assists = match_stats_qs.aggregate(avg=models.Avg('assists'))['avg'] or 0
        avg_blocks = match_stats_qs.aggregate(avg=models.Avg('blocks'))['avg'] or 0
        avg_aces = match_stats_qs.aggregate(avg=models.Avg('aces'))['avg'] or 0
        avg_errors = match_stats_qs.aggregate(avg=models.Avg('errors'))['avg'] or 0
    else:
        # Use summary fields
        total_matches = None
        avg_points = getattr(player, 'total_kills', 0)  # kills as points
        avg_assists = 0
        avg_blocks = getattr(player, 'total_blocks', 0)
        avg_aces = getattr(player, 'total_aces', 0)
        avg_errors = 0

    # Use team averages if provided
    team_points = team_averages['points'] if team_averages and 'points' in team_averages else 5
    team_assists = team_averages['assists'] if team_averages and 'assists' in team_averages else 2
    team_blocks = team_averages['blocks'] if team_averages and 'blocks' in team_averages else 2
    team_aces = team_averages['aces'] if team_averages and 'aces' in team_averages else 1
    team_errors = team_averages['errors'] if team_averages and 'errors' in team_averages else 3

    # Simple thresholds/relative checks
    if avg_points < max(2, 0.7 * team_points):
        gaps.append('Low points scored: Consider working on attack and finishing. ')
    if avg_assists < max(1, 0.7 * team_assists):
        gaps.append('Low assists: Improve playmaking and support.')
    if avg_blocks < max(1, 0.7 * team_blocks):
        gaps.append('Low blocks: Focus on blocking drills.')
    if avg_aces < max(0.5, 0.7 * team_aces):
        gaps.append('Low aces: Serve practice recommended.')
    if avg_errors > min(5, 1.5 * team_errors):
        gaps.append('High errors: Reduce mistakes in play.')
    return gaps


def generate_ai_insights(player, match_stats_qs=None, team_averages=None):
    """
    Generate AI insights for a player: strengths, weaknesses, and suggested focus areas.
    Uses player stats and performance gaps to create actionable insights.
    """
    insights = {
        'strengths': [],
        'weaknesses': [],
        'focus_areas': []
    }
    
    # Use match stats if available, else fallback to player summary
    if match_stats_qs is not None and match_stats_qs.exists():
        avg_points = match_stats_qs.aggregate(avg=models.Avg('points_scored'))['avg'] or 0
        avg_assists = match_stats_qs.aggregate(avg=models.Avg('assists'))['avg'] or 0
        avg_blocks = match_stats_qs.aggregate(avg=models.Avg('blocks'))['avg'] or 0
        avg_aces = match_stats_qs.aggregate(avg=models.Avg('aces'))['avg'] or 0
        avg_errors = match_stats_qs.aggregate(avg=models.Avg('errors'))['avg'] or 0
    else:
        avg_points = getattr(player, 'total_kills', 0)
        avg_blocks = getattr(player, 'total_blocks', 0)
        avg_aces = getattr(player, 'total_aces', 0)
        avg_assists = 0
        avg_errors = 0

    # Team averages for comparison
    team_points = team_averages['points'] if team_averages and 'points' in team_averages else 5
    team_assists = team_averages['assists'] if team_averages and 'assists' in team_averages else 2
    team_blocks = team_averages['blocks'] if team_averages and 'blocks' in team_averages else 2
    team_aces = team_averages['aces'] if team_averages and 'aces' in team_averages else 1
    team_errors = team_averages['errors'] if team_averages and 'errors' in team_averages else 3

    # Strengths (above average)
    if avg_points >= team_points:
        insights['strengths'].append('Strong attacking ability with high points scored')
    if avg_blocks >= team_blocks:
        insights['strengths'].append('Effective blocker at the net')
    if avg_aces >= team_aces:
        insights['strengths'].append('Consistent server with good ace rate')
    if avg_errors <= 0.7 * team_errors:
        insights['strengths'].append('Low error count - reliable in pressure situations')

    # Weaknesses (below average)
    if avg_points < 0.7 * team_points:
        insights['weaknesses'].append('Points scored below team average - needs attack work')
    if avg_assists < 0.7 * team_assists:
        insights['weaknesses'].append('Limited playmaking contribution')
    if avg_blocks < 0.7 * team_blocks:
        insights['weaknesses'].append('Blocking needs improvement')
    if avg_aces < 0.7 * team_aces:
        insights['weaknesses'].append('Serving consistency could improve')
    if avg_errors > 1.3 * team_errors:
        insights['weaknesses'].append('High error rate - needs to reduce unforced errors')

    # Focus areas (suggested improvements)
    if not insights['strengths']:
        insights['focus_areas'].append('Work on all fundamental skills to build strengths')
    if avg_points < team_points:
        insights['focus_areas'].append('Focus on attack finishing and spiking drills')
    if avg_blocks < team_blocks:
        insights['focus_areas'].append('Practice blocking timing and positioning')
    if avg_aces < team_aces:
        insights['focus_areas'].append('Improve serve consistency and placement')
    if avg_errors > team_errors:
        insights['focus_areas'].append('Reduce errors through better decision making')

    # If no specific weaknesses, suggest general improvement
    if not insights['weaknesses'] and not insights['focus_areas']:
        insights['focus_areas'].append('Maintain current performance level')

    return insights

# --- End Performance Gap Detection ---


@login_required
@redirect_pending_users
def smarttrain_view(request):
    if not user_is_coach(request.user):
        raise PermissionDenied

    selection_source = request.POST if request.method == 'POST' else request.GET
    team_choices = get_team_choices()
    selected_team = selection_source.get('team', '')
    if not selected_team and team_choices:
        selected_team = team_choices[0][0]

    players_queryset = VoleyPlayer.objects.all().order_by('name')
    if selected_team:
        players_queryset = players_queryset.filter(team_name=selected_team)

    selected_player_id = selection_source.get('player')
    if selected_player_id:
        selected_player = players_queryset.filter(id=selected_player_id).first()
        if not selected_player:
            selected_player = players_queryset.first()
    else:
        selected_player = players_queryset.first()

    analysis_generated = request.method == 'POST' or request.GET.get('generate') == '1'

    attendance_analysis = None
    attendance_overview = None
    performance_analysis = None
    generated_plan = ''
    recommended_focus = []
    saved_plan_record = None
    plan_form = SmartTrainPlanForm()

    # Saved drills are shown directly on SmartTrain so the coach can manually edit them.
    saved_drills = Drill.objects.filter(created_by=request.user).order_by('-updated_at', '-created_at')

    if analysis_generated and selected_player:
        attendance_analysis = build_player_attendance_analysis(selected_player)
        attendance_overview = build_team_attendance_overview(selected_player.team_name)
        performance_analysis = build_player_performance_analysis(selected_player)
        recommended_focus = []
        if attendance_analysis['focus_points']:
            recommended_focus.append(attendance_analysis['focus_points'][0])
        recommended_focus.extend(
            weakness['title']
            for weakness in performance_analysis['weaknesses'][:2]
            if weakness['title'] not in recommended_focus
        )
        if not recommended_focus:
            recommended_focus.append('Maintain current training rhythm and review after the next cycle.')
        generated_plan = generate_smarttrain_plan(
            selected_player,
            attendance_analysis,
            performance_analysis,
        )

        saved_plan_record = SmartTrainPlan.objects.filter(player=selected_player).first()
        initial_plan_text = saved_plan_record.saved_plan if saved_plan_record and saved_plan_record.saved_plan else generated_plan

        if request.method == 'POST':
            plan_form = SmartTrainPlanForm(request.POST, instance=saved_plan_record)
            if plan_form.is_valid():
                plan_record = plan_form.save(commit=False)
                plan_record.player = selected_player
                plan_record.updated_by = request.user
                plan_record.team_name = selected_player.team_name
                plan_record.analysis_date = timezone.localdate()
                plan_record.attendance_summary = format_attendance_summary(attendance_analysis)
                plan_record.performance_summary = format_performance_summary(performance_analysis)
                plan_record.generated_plan = generated_plan
                plan_record.save()
                log_admin_activity(
                    request.user,
                    'Updated SmartTrain plan',
                    'SmartTrainPlan',
                    str(plan_record),
                    f'Manual SmartTrain plan edit for {selected_player.name}',
                )
                messages.success(request, 'SmartTrain plan saved successfully.')
                return redirect(
                    f"{reverse('smarttrain')}?team={selected_player.team_name}"
                    f"&player={selected_player.id}&generate=1"
                )
        else:
            plan_form = SmartTrainPlanForm(
                instance=saved_plan_record,
                initial={'saved_plan': initial_plan_text},
            )

    return render(request, 'myapp1/smarttrain.html', {
        'team_choices': team_choices,
        'selected_team': selected_team,
        'players': players_queryset,
        'selected_player_id': str(selected_player.id) if selected_player else '',
        'analysis_generated': analysis_generated,
        'selected_player': selected_player,
        'attendance_analysis': attendance_analysis,
        'attendance_overview': attendance_overview,
        'performance_analysis': performance_analysis,
        'recommended_focus': recommended_focus,
        'generated_plan': generated_plan,
        'plan_form': plan_form,
        'saved_plan_record': saved_plan_record,
        'saved_drills': saved_drills,
    })

@login_required
@redirect_pending_users
def ai_drill_review_view(request):
    """View for coaches to review, edit, and save AI-generated drills."""
    if not user_is_coach(request.user):
        raise PermissionDenied

    ai_drill = {
        'title': 'Serve and Receive Challenge',
        'description': 'Players serve to zones, receivers must pass to target. Rotate after each serve. Focus: accuracy and communication.'
    }

    if request.method == 'POST':
        form = DrillForm(request.POST)
        if form.is_valid():
            drill = form.save(commit=False)
            drill.created_by = request.user
            drill.is_ai_generated = True
            drill.save()
            log_admin_activity(
                request.user,
                'Saved drill',
                'Drill',
                drill.title,
                'AI-generated drill saved'
            )
            messages.success(request, 'Drill saved successfully!')
            return redirect('ai_drill_review')
    else:
        form = DrillForm(initial=ai_drill)

    return render(request, 'myapp1/ai_drill_review.html', {
        'form': form,
        'ai_drill': ai_drill,
    })


@login_required
def edit_drill_view(request, drill_id):
    if not user_is_coach(request.user):
        raise PermissionDenied

    drill = get_object_or_404(Drill, id=drill_id, created_by=request.user)

    if request.method == 'POST':
        form = DrillForm(request.POST, instance=drill)
        if form.is_valid():
            updated_drill = form.save()
            log_admin_activity(
                request.user,
                'Updated drill',
                'Drill',
                updated_drill.title,
                'Manual drill edit'
            )
            messages.success(request, 'Drill updated successfully.')
            return redirect('ai_drill_review')
    else:
        form = DrillForm(instance=drill)

    return render(request, 'myapp1/drill_form.html', {
        'form': form,
        'drill': drill,
        'title': 'Edit Drill',
    })
