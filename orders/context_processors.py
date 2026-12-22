from .models import OrderNotification
from reservations.models import ReservationNotification


def notifications_summary(request):
    if not request.user.is_authenticated:
        return {'unread_notifications_count': 0}

    unread_orders = OrderNotification.objects.filter(
        order__user=request.user,
        is_read=False
    ).count()

    unread_reservations = ReservationNotification.objects.filter(
        reservation__user=request.user,
        is_read=False
    ).count()

    return {
        'unread_notifications_count': unread_orders + unread_reservations
    }