from orders.models import Notification


def order_navigation(request):
    if not request.user.is_authenticated:
        return {
            'unread_notifications_count': 0,
            'can_access_kitchen': False,
        }

    unread_count = Notification.objects.filter(
        user=request.user,
        is_read=False
    ).count()

    can_access_kitchen = (
        request.user.is_superuser
        or request.user.is_staff
        or getattr(request.user, 'role', None) in ('cook', 'manager')
    )

    return {
        'unread_notifications_count': unread_count,
        'can_access_kitchen': can_access_kitchen,
    }
