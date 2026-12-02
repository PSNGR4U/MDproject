from .models import OrderNotification


def notifications_summary(request):
    if not request.user.is_authenticated:
        return {
            'unread_notifications_count': 0
        }

    unread_count = OrderNotification.objects.filter(
        order__user=request.user,
        is_read=False
    ).count()

    return {
        'unread_notifications_count': unread_count
    }