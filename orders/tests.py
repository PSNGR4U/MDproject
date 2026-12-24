
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from orders.models import OrderNotification
from menu.models import Category, Dish
from .models import Order, OrderItem
from unittest.mock import patch
from django.db import IntegrityError, transaction

User = get_user_model()


class CheckoutTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='testclient',
            password='testpassword123'
        )

        self.category = Category.objects.create(
            name='Pizza'
        )

        self.dish = Dish.objects.create(
            name='Margherita',
            description='Classic pizza',
            price=Decimal('35.00'),
            category=self.category
        )

        self.client.force_login(self.user)

        session = self.client.session
        session['cart'] = {
            str(self.dish.id): {'quantity': 2}
        }
        session.save()

    def test_checkout_page_loads(self):
        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Podsumowanie zamówienia')
        self.assertContains(response, 'name="customer_name"')
        self.assertContains(response, 'name="phone"')

    def test_checkout_creates_order_and_items(self):
        response = self.client.post(
            reverse('checkout'),
            {
                'customer_name': 'Test Client',
                'phone': '+48 123 456 789'
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

        order = Order.objects.first()

        self.assertEqual(order.user, self.user)
        self.assertEqual(order.customer_name, 'Test Client')
        self.assertEqual(order.phone, '+48 123 456 789')
        self.assertEqual(order.status, Order.Status.PENDING)

        item = order.items.first()

        self.assertEqual(item.dish, self.dish)
        self.assertEqual(item.dish_name, 'Margherita')
        self.assertEqual(item.unit_price, Decimal('35.00'))
        self.assertEqual(item.quantity, 2)

        self.assertEqual(order.total_price, Decimal('70.00'))

    def test_checkout_clears_cart_after_success(self):
        self.client.post(
            reverse('checkout'),
            {
                'customer_name': 'Test Client',
                'phone': '+48 123 456 789'
            }
        )

        session = self.client.session

        self.assertNotIn('cart', session)

    def test_invalid_phone_does_not_create_order(self):
        response = self.client.post(
            reverse('checkout'),
            {
                'customer_name': 'Test Client',
                'phone': 'abc'
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

    def test_unauthenticated_user_cannot_checkout(self):
        self.client.logout()

        response = self.client.get(reverse('checkout'))

        self.assertRedirects(
            response,
            '/login/?next=/orders/checkout/'
        )


    def test_empty_cart_redirects_to_cart(self):
        session = self.client.session
        session['cart'] = {}
        session.save()

        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('cart_detail'))
        self.assertEqual(Order.objects.count(), 0)

    def test_invalid_form_preserves_cart(self):
        response = self.client.post(
            reverse('checkout'),
            {
                'customer_name': 'Test Client',
                'phone': 'abc',
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

        session = self.client.session
        self.assertIn('cart', session)
        self.assertEqual(
            session['cart'][str(self.dish.id)]['quantity'],
            2,
        )

    def test_second_submission_does_not_create_duplicate_order(self):
        data = {
            'customer_name': 'Test Client',
            'phone': '+48 123 456 789',
        }

        first_response = self.client.post(
            reverse('checkout'),
            data,
        )

        second_response = self.client.post(
            reverse('checkout'),
            data,
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_order_creation_rolls_back_if_item_creation_fails(self):
        with patch(
            'orders.views.OrderItem.objects.create',
            side_effect=Exception('Test database error'),
        ):
            with self.assertRaises(Exception):
                self.client.post(
                    reverse('checkout'),
                    {
                        'customer_name': 'Test Client',
                        'phone': '+48 123 456 789',
                    }
                )

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

        session = self.client.session
        self.assertIn('cart', session)
        self.assertEqual(
            session['cart'][str(self.dish.id)]['quantity'],
            2,
        )



class OrderIntegrityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='orderintegrity',
            password='testpassword123'
        )

        self.category = Category.objects.create(name='Pizza')

        self.dish = Dish.objects.create(
            name='Margherita',
            description='Classic pizza',
            price=Decimal('35.00'),
            category=self.category
        )

        self.order = Order.objects.create(
            user=self.user,
            customer_name='Test Client',
            phone='+48 123 456 789'
        )

        self.item = OrderItem.objects.create(
            order=self.order,
            dish=self.dish,
            dish_name=self.dish.name,
            unit_price=self.dish.price,
            quantity=2
        )

    def test_total_price_is_calculated_correctly(self):
        self.assertEqual(
            self.item.total_price,
            Decimal('70.00')
        )
        self.assertEqual(
            self.order.total_price,
            Decimal('70.00')
        )

    def test_order_keeps_original_price_after_dish_price_change(self):
        self.dish.price = Decimal('45.00')
        self.dish.save()

        self.item.refresh_from_db()

        self.assertEqual(
            self.item.unit_price,
            Decimal('35.00')
        )
        self.assertEqual(
            self.order.total_price,
            Decimal('70.00')
        )

    def test_order_keeps_item_data_after_dish_deletion(self):
        self.dish.delete()

        self.item.refresh_from_db()

        self.assertIsNone(self.item.dish)
        self.assertEqual(self.item.dish_name, 'Margherita')
        self.assertEqual(self.item.unit_price, Decimal('35.00'))
        self.assertEqual(self.order.total_price, Decimal('70.00'))

    def test_order_total_price_with_multiple_items(self):
        OrderItem.objects.create(
            order=self.order,
            dish=self.dish,
            dish_name='Margherita',
            unit_price=Decimal('35.00'),
            quantity=1
        )

        self.assertEqual(
            self.order.total_price,
            Decimal('105.00')
        )

    def test_zero_quantity_fails_validation(self):
        item = OrderItem(
            order=self.order,
            dish=self.dish,
            dish_name='Margherita',
            unit_price=Decimal('35.00'),
            quantity=0
        )

        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_negative_price_fails_validation(self):
        item = OrderItem(
            order=self.order,
            dish=self.dish,
            dish_name='Margherita',
            unit_price=Decimal('-10.00'),
            quantity=1
        )

        with self.assertRaises(ValidationError):
            item.full_clean()


    def test_negative_price_fails_validation(self):
        item = OrderItem(
            order=self.order,
            dish=self.dish,
            dish_name='Margherita',
            unit_price=Decimal('-10.00'),
            quantity=1
        )

        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_database_rejects_zero_quantity(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrderItem.objects.create(
                    order=self.order,
                    dish=self.dish,
                    dish_name='Margherita',
                    unit_price=Decimal('35.00'),
                    quantity=0
                )

    def test_database_rejects_negative_price(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrderItem.objects.create(
                    order=self.order,
                    dish=self.dish,
                    dish_name='Margherita',
                    unit_price=Decimal('-10.00'),
                    quantity=1
                )



class MyOrdersTests(TestCase):

    def setUp(self):
        self.client_user = User.objects.create_user(
            username='client1',
            password='testpassword123'
        )

        self.other_user = User.objects.create_user(
            username='client2',
            password='testpassword123'
        )

        self.order = Order.objects.create(
            user=self.client_user,
            customer_name='Client One',
            phone='+48 123 456 789'
        )

        self.other_order = Order.objects.create(
            user=self.other_user,
            customer_name='Client Two',
            phone='+48 987 654 321'
        )

    def test_my_orders_shows_only_own_orders(self):
        self.client.force_login(self.client_user)

        response = self.client.get(reverse('my_orders'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'#{self.order.id}')

        self.assertEqual(
            list(response.context["orders"]),
            [self.order],
        )

    def test_order_detail_shows_own_order(self):
        self.client.force_login(self.client_user)

        response = self.client.get(
            reverse('order_detail', args=[self.order.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Client One')
        self.assertContains(response, 'Pending')

    def test_user_cannot_view_another_users_order(self):
        self.client.force_login(self.client_user)

        response = self.client.get(
            reverse('order_detail', args=[self.other_order.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_user_cannot_view_my_orders(self):
        response = self.client.get(reverse('my_orders'))

        self.assertRedirects(
            response,
            '/login/?next=/orders/my-orders/'
        )

    def test_unauthenticated_user_cannot_view_order_detail(self):
        response = self.client.get(
            reverse('order_detail', args=[self.order.id])
        )

        self.assertRedirects(
            response,
            f'/login/?next=/orders/my-orders/{self.order.id}/'
        )

    def test_my_orders_can_be_filtered_by_status(self):
        self.order.status = Order.Status.READY
        self.order.save()

        self.client.force_login(self.client_user)

        response = self.client.get(
            reverse('my_orders'),
            {'status': Order.Status.READY}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['selected_status'],
            Order.Status.READY
        )
        self.assertEqual(
            list(response.context['orders']),
            [self.order]
        )

    def test_invalid_status_filter_is_ignored(self):
        self.client.force_login(self.client_user)

        response = self.client.get(
            reverse('my_orders'),
            {'status': 'invalid_status'}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['selected_status'], '')
        self.assertEqual(
            list(response.context['orders']),
            [self.order]
        )

    def test_my_orders_pagination_shows_ten_orders_per_page(self):
        for i in range(11):
            Order.objects.create(
                user=self.client_user,
                customer_name=f'Client One {i}',
                phone='+48 123 456 789'
            )

        self.client.force_login(self.client_user)

        first_page = self.client.get(
            reverse('my_orders'),
            {'page': 1}
        )

        second_page = self.client.get(
            reverse('my_orders'),
            {'page': 2}
        )

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(second_page.status_code, 200)

        self.assertEqual(len(first_page.context['orders']), 10)
        self.assertEqual(len(second_page.context['orders']), 2)

        self.assertEqual(
            first_page.context['orders'].paginator.count,
            12
        )

    def test_pagination_preserves_status_filter(self):
        self.order.status = Order.Status.READY
        self.order.save()

        for i in range(11):
            Order.objects.create(
                user=self.client_user,
                customer_name=f'Ready Client {i}',
                phone='+48 123 456 789',
                status=Order.Status.READY
            )

        self.client.force_login(self.client_user)

        response = self.client.get(
            reverse('my_orders'),
            {'status': Order.Status.READY, 'page': 1}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'status=ready&page=2')




class KitchenTests(TestCase):

    def setUp(self):
        self.cook = User.objects.create_user(
            username='cook1',
            password='testpassword123',
            role=User.Role.COOK
        )

        self.manager = User.objects.create_user(
            username='manager1',
            password='testpassword123',
            role=User.Role.MANAGER
        )

        self.client_user = User.objects.create_user(
            username='client3',
            password='testpassword123',
            role=User.Role.CLIENT
        )

        self.order = Order.objects.create(
            user=self.client_user,
            customer_name='Test Client',
            phone='+48 123 456 789'
        )

    def test_cook_can_open_kitchen(self):
        self.client.force_login(self.cook)

        response = self.client.get(reverse('kitchen'))

        self.assertEqual(response.status_code, 200)

    def test_manager_can_open_kitchen(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse('kitchen'))

        self.assertEqual(response.status_code, 200)

    def test_client_cannot_open_kitchen(self):
        self.client.force_login(self.client_user)

        response = self.client.get(reverse('kitchen'))

        self.assertEqual(response.status_code, 403)

    def test_cook_can_update_order_status(self):
        self.client.force_login(self.cook)

        response = self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )

        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.order.status, Order.Status.PREPARING)

    def test_client_cannot_update_order_status(self):
        self.client.force_login(self.client_user)

        response = self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.READY}
        )

        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_get_request_does_not_change_status(self):
        self.client.force_login(self.cook)

        response = self.client.get(
            reverse('update_order_status', args=[self.order.id])
        )

        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_invalid_status_is_not_saved(self):
        self.client.force_login(self.cook)

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': 'invalid_status'}
        )

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, Order.Status.PENDING)



    def test_manager_can_update_order_status(self):
        self.client.force_login(self.manager)


        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )


        response = self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.READY}
        )

        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.order.status, Order.Status.READY)



    def test_anonymous_user_cannot_open_kitchen(self):
        response = self.client.get(reverse('kitchen'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)


    def test_anonymous_user_cannot_update_order_status(self):
        response = self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.READY}
        )

        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)
        self.assertEqual(self.order.status, Order.Status.PENDING)


    def test_kitchen_displays_status_form_for_each_order(self):
        self.client.force_login(self.cook)

        response = self.client.get(reverse('kitchen'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Update status')
        self.assertIn('status_form', response.context['orders'][0].__dict__)



    def test_notification_is_created_when_order_becomes_ready(self):
        self.client.force_login(self.cook)


        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )


        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.READY}
        )

        self.assertTrue(
            OrderNotification.objects.filter(order=self.order).exists()
        )


    def test_notification_is_not_created_for_other_status(self):
        self.client.force_login(self.cook)

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )

        self.assertFalse(
            OrderNotification.objects.filter(order=self.order).exists()
        )


    def test_cook_cannot_complete_order(self):
        self.client.force_login(self.cook)

        self.order.status = Order.Status.READY
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.COMPLETED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.READY)

    def test_cook_cannot_cancel_order(self):
        self.client.force_login(self.cook)

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.CANCELLED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_manager_can_cancel_order(self):
        self.client.force_login(self.manager)

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.CANCELLED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)

    def test_manager_can_complete_ready_order(self):
        self.client.force_login(self.manager)

        self.order.status = Order.Status.READY
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.COMPLETED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)

    def test_completed_order_cannot_change_status(self):
        self.client.force_login(self.manager)

        self.order.status = Order.Status.COMPLETED
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)

    def test_cook_cannot_skip_pending_to_ready(self):
        self.client.force_login(self.cook)

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.READY}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_cook_cannot_revert_ready_to_preparing(self):
        self.client.force_login(self.cook)

        self.order.status = Order.Status.READY
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.PREPARING}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.READY)

    def test_manager_can_cancel_preparing_order(self):
        self.client.force_login(self.manager)

        self.order.status = Order.Status.PREPARING
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.CANCELLED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)

    def test_manager_can_cancel_ready_order(self):
        self.client.force_login(self.manager)

        self.order.status = Order.Status.READY
        self.order.save()

        self.client.post(
            reverse('update_order_status', args=[self.order.id]),
            {'status': Order.Status.CANCELLED}
        )

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)


class NotificationsTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='notification_user',
            password='testpassword123'
        )

        self.other_user = User.objects.create_user(
            username='other_notification_user',
            password='testpassword123'
        )

        self.order = Order.objects.create(
            user=self.user,
            customer_name='Test Client',
            phone='+48 123 456 789',
            status=Order.Status.READY
        )

        self.other_order = Order.objects.create(
            user=self.other_user,
            customer_name='Other Client',
            phone='+48 987 654 321',
            status=Order.Status.READY
        )

        self.notification = OrderNotification.objects.create(
            order=self.order
        )

        self.other_notification = OrderNotification.objects.create(
            order=self.other_order
        )

    def test_user_sees_only_own_notifications(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('notifications'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'Zamówienie #{self.order.id} jest gotowe do odbioru!'
        )
        self.assertNotContains(
            response,
            f'Zamówienie #{self.other_order.id} jest gotowe do odbioru!'
        )

    def test_opening_notifications_marks_them_as_read(self):
        self.client.force_login(self.user)

        self.client.get(reverse('notifications'))

        self.notification.refresh_from_db()

        self.assertTrue(self.notification.is_read)

    def test_unauthenticated_user_cannot_view_notifications(self):
        response = self.client.get(reverse('notifications'))

        self.assertRedirects(
            response,
            '/login/?next=/orders/notifications/'
        )


    def test_opening_notifications_does_not_mark_other_users_notifications_as_read(self):
        self.client.force_login(self.user)

        self.client.get(reverse('notifications'))

        self.other_notification.refresh_from_db()

        self.assertFalse(self.other_notification.is_read)

    def test_read_notification_stays_read_after_reopening_page(self):
        self.client.force_login(self.user)

        self.client.get(reverse('notifications'))

        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)

        self.client.get(reverse('notifications'))

        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)

    def test_user_without_notifications_sees_empty_page(self):
        new_user = User.objects.create_user(
            username='empty_notifications_user',
            password='testpassword123'
        )

        self.client.force_login(new_user)

        response = self.client.get(reverse('notifications'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['notifications']), 0)
