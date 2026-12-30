from .models import Favourite, Notification, UserProfile


def drivego_context(request):
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {}

    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'full_name': request.user.get_full_name() or request.user.username},
    )
    notifications = list(Notification.objects.filter(user=request.user)[:6])
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
    favourite_count = Favourite.objects.filter(user=request.user).count()

    return {
        'user_profile': profile,
        'nav_notifications': notifications,
        'unread_notification_count': unread_count,
        'nav_favourite_count': favourite_count,
    }
