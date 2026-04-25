from .models import Notification, UserProfile


def notifications_context(request):
    unread_count = 0
    if request.user.is_authenticated:
        try:
            profile = request.user.profile
        except UserProfile.DoesNotExist:
            profile = None
        is_pending = isinstance(profile, UserProfile) and profile.role == 'Pending'
        if not is_pending:
            unread_count = Notification.objects.filter(
                user=request.user,
                is_read=False,
            ).count()

    return {
        'notification_unread_count': unread_count,
    }
