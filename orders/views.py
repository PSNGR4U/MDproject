from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cart.cart import Cart
from .forms import OrderCreateForm
from .models import Notification, Order, OrderItem


def is_kitchen_staff(user):
    return user.is_authenticated and (
        user.is_superuser
        or user.is_staff
        or getattr(user, 'role', None) in ('cook', 'manager')
    )


def kitchen_required(view_func):
    @wraps(view_func)
    @login_required(login_url='login')
    def wrapper(request, *args, **kwargs):
        if not is_kitchen_staff(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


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
    orders = (
        Order.objects.filter(user=request.user)
        .prefetch_related('items')
        .order_by('-created_at')
    )
    return render(
        request,
        'orders/my_orders.html',
        {'orders': orders}
    )


@login_required(login_url='login')
def order_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related('user').prefetch_related('items'),
        pk=order_id
    )

    if order.user != request.user and not is_kitchen_staff(request.user):
        raise PermissionDenied

    if order.user == request.user:
        Notification.objects.filter(
            user=request.user,
            order=order,
            is_read=False
        ).update(is_read=True)

    return render(
        request,
        'orders/order_detail.html',
        {'order': order}
    )


@kitchen_required
def kitchen_panel(request):
    status_filter = request.GET.get('status', '').strip()
    orders = (
        Order.objects.select_related('user')
        .prefetch_related('items')
        .order_by('-created_at')
    )

    valid_statuses = {choice[0] for choice in Order.Status.choices}
    if status_filter in valid_statuses:
        orders = orders.filter(status=status_filter)
    else:
        status_filter = ''

    return render(
        request,
        'orders/kitchen_panel.html',
        {
            'orders': orders,
            'status_choices': Order.Status.choices,
            'status_filter': status_filter,
        }
    )


@kitchen_required
@require_POST
def update_order_status(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.POST.get('status', '').strip()
    valid_statuses = {choice[0] for choice in Order.Status.choices}

    if new_status in valid_statuses and new_status != order.status:
        previous_status = order.status
        order.status = new_status
        order.save(update_fields=['status'])

        if new_status == Order.Status.READY and previous_status != Order.Status.READY:
            Notification.objects.create(
                user=order.user,
                order=order,
                message=f"Twoje zamówienie #{order.id} jest gotowe do odbioru! (Na wynos)"
            )

    next_url = request.POST.get('next') or 'kitchen_panel'
    if next_url.startswith('/'):
        return redirect(next_url)
    return redirect('kitchen_panel')


@login_required(login_url='login')
def notifications_list(request):
    notifications = (
        Notification.objects.filter(user=request.user)
        .select_related('order')
        .order_by('-created_at')
    )
    return render(
        request,
        'orders/notifications.html',
        {'notifications': notifications}
    )


@login_required(login_url='login')
@require_POST
def mark_notifications_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return redirect('notifications')