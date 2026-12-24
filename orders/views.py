from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db import transaction
from accounts.decorators import role_required
from cart.cart import Cart
from .forms import OrderCreateForm, OrderStatusForm
from .models import Order, OrderItem, OrderNotification
from reservations.models import ReservationNotification


@login_required(login_url='login')
def checkout(request):
    cart = Cart(request)
    cart_items = list(cart)

    if not cart_items:
        return redirect('cart_detail')

    if request.method == 'POST':
        form = OrderCreateForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)

                order.user = request.user
                order.save()

                for item in cart_items:
                    OrderItem.objects.create(
                        order=order,
                        dish=item['dish'],
                        dish_name=item['dish'].name,
                        unit_price=item['dish'].price,
                        quantity=item['quantity'],
                    )

            cart.session.pop('cart', None)
            cart.session.modified = True

            return render(
                request,
                'orders/order_created.html',
                {'order': order}
            )

    else:
        form = OrderCreateForm()

    return render(
        request,
        'orders/checkout.html',
        {
            'form': form,
            'cart_items': cart_items,
            'cart': cart,
        }
    )


@login_required(login_url='login')
def my_orders(request):
    orders = Order.objects.filter(
        user=request.user
    ).prefetch_related(
        'items'
    ).order_by('-created_at', '-id')

    selected_status = request.GET.get('status', '')

    valid_statuses = dict(Order.Status.choices)

    if selected_status in valid_statuses:
        orders = orders.filter(status=selected_status)
    else:
        selected_status = ''

    paginator = Paginator(orders, 10)
    orders_page = paginator.get_page(request.GET.get('page'))

    return render(
        request,
        'orders/my_orders.html',
        {
            'orders': orders_page,
            'status_choices': Order.Status.choices,
            'selected_status': selected_status,
        }
    )



@login_required(login_url='login')
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.prefetch_related('items'),
        pk=pk,
        user=request.user
    )

    return render(
        request,
        'orders/order_detail.html',
        {'order': order}
    )

@login_required(login_url='login')
def notifications(request):
    order_notifications = list(
        OrderNotification.objects.filter(
            order__user=request.user
        ).select_related(
            'order'
        )
    )

    reservation_notifications = list(
        ReservationNotification.objects.filter(
            reservation__user=request.user
        ).select_related(
            'reservation'
        )
    )

    for notification in order_notifications:
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read'])

    for notification in reservation_notifications:
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read'])

    all_notifications = sorted(
        order_notifications + reservation_notifications,
        key=lambda notification: notification.created_at,
        reverse=True
    )

    return render(
        request,
        'orders/notifications.html',
        {'notifications': all_notifications}
    )

@role_required('manager', 'cook')
def kitchen(request):
    orders = Order.objects.prefetch_related(
        'items'
    ).select_related(
        'user'
    ).order_by('-created_at')

    for order in orders:
        order.status_form = OrderStatusForm(instance=order)

    return render(
        request,
        'orders/kitchen.html',
        {'orders': orders}
    )



@role_required('manager', 'cook')
def update_order_status(request, pk):
    if request.method != 'POST':
        return redirect('kitchen')

    order = get_object_or_404(Order, pk=pk)
    old_status = order.status

    form = OrderStatusForm(request.POST, instance=order)

    if form.is_valid():
        new_status = form.cleaned_data['status']

        allowed_transitions = {
            Order.Status.PENDING: [Order.Status.PREPARING],
            Order.Status.PREPARING: [Order.Status.READY],
            Order.Status.READY: [],
        }

        is_manager = (
            request.user.role == 'manager'
            or request.user.is_superuser
        )

        if is_manager:
            allowed_transitions[Order.Status.PENDING].append(
                Order.Status.CANCELLED
            )
            allowed_transitions[Order.Status.PREPARING].append(
                Order.Status.CANCELLED
            )
            allowed_transitions[Order.Status.READY].extend([
                Order.Status.COMPLETED,
                Order.Status.CANCELLED,
            ])

        if new_status in allowed_transitions.get(old_status, []):
            order.status = new_status
            order.save(update_fields=['status'])

            if new_status == Order.Status.READY:
                OrderNotification.objects.get_or_create(
                    order=order
                )

    return redirect('kitchen')
