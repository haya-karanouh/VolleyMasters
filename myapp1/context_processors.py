from .models import Notification, UserProfile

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
            unread_count = Notification.objects.filter(
                user=request.user,
                is_read=False,
                related_announcement__isnull=False,
            ).count()

    return {
        'user_profile': profile,
        'announcement_unread_count': unread_count,
    }
