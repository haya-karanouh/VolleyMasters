from .models import Announcement, AnnouncementRead, UserProfile

def user_profile(request):
    profile = None
    unread_count = 0

    if request.user.is_authenticated:
        try:
            profile = UserProfile.objects.get(user=request.user)
        except UserProfile.DoesNotExist:
            profile = None
        is_pending = isinstance(profile, UserProfile) and profile.role == 'Pending'
        if not is_pending:
            read_ids = AnnouncementRead.objects.filter(
                user=request.user
            ).values_list('announcement_id', flat=True)
            unread_count = Announcement.objects.filter(
                is_archived=False
            ).exclude(
                id__in=read_ids
            ).count()

    return {
        'user_profile': profile,
        'announcement_unread_count': unread_count,
    }
