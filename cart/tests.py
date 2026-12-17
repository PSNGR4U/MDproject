from decimal import Decimal
from django.test import RequestFactory
from django.test import TestCase
from django.urls import reverse

from menu.models import Category, Dish
from .cart import Cart


class CartTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name='Pizza')

        self.dish = Dish.objects.create(
            name='Margherita',
            description='Classic Italian pizza',
            price='12.50',
            category=self.category,
        )
        self.factory = RequestFactory()
        self.request = self.factory.get('/cart/')
        self.request.session = {}

    def test_add_dish_to_cart(self):
        response = self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 1}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.session['cart'][str(self.dish.id)]['quantity'],
            1
        )

    def test_cart_length(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 3}
        )

        cart = Cart(self.client)
        self.assertEqual(len(cart), 3)

    def test_cart_total_price(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 2}
        )

        cart = Cart(self.client)
        self.assertEqual(cart.get_total_price(), Decimal('25.00'))

    def test_adding_same_dish_increases_quantity(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 1}
        )

        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 1}
        )

        self.assertEqual(
            self.client.session['cart'][str(self.dish.id)]['quantity'],
            2
        )

    def test_update_dish_quantity(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 1}
        )

        self.client.post(
            reverse('cart_update', args=[self.dish.id]),
            {'quantity': 5}
        )

        self.assertEqual(
            self.client.session['cart'][str(self.dish.id)]['quantity'],
            5
        )

    def test_remove_dish_from_cart(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 1}
        )

        self.client.post(
            reverse('cart_remove', args=[self.dish.id])
        )

        self.assertEqual(
            self.client.session.get('cart', {}),
            {}
        )

    def test_invalid_quantity_does_not_add_dish(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 'abc'}
        )

        self.assertEqual(
            self.client.session.get('cart', {}),
            {}
        )

    def test_negative_quantity_does_not_add_dish(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': -2}
        )

        self.assertEqual(
            self.client.session.get('cart', {}),
            {}
        )

    def test_negative_quantity_does_not_remove_existing_dish(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 3}
        )

        self.client.post(
            reverse('cart_update', args=[self.dish.id]),
            {'quantity': -2}
        )

        self.assertEqual(
            self.client.session['cart'][str(self.dish.id)]['quantity'],
            3
        )

    def test_cart_add_rejects_get_request(self):
        response = self.client.get(
            reverse('cart_add', args=[self.dish.id])
        )

        self.assertEqual(response.status_code, 405)

    def test_cart_update_rejects_get_request(self):
        response = self.client.get(
            reverse('cart_update', args=[self.dish.id])
        )

        self.assertEqual(response.status_code, 405)

    def test_cart_remove_rejects_get_request(self):
        response = self.client.get(
            reverse('cart_remove', args=[self.dish.id])
        )

        self.assertEqual(response.status_code, 405)

    def test_deleted_dish_is_not_counted_in_cart(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 2}
        )

        self.dish.delete()

        cart = Cart(self.client)

        self.assertEqual(len(cart), 0)
        self.assertEqual(cart.get_total_price(), Decimal('0.00'))
        self.assertEqual(list(cart), [])

    def test_deleted_dish_is_removed_from_session(self):
        self.client.post(
            reverse('cart_add', args=[self.dish.id]),
            {'quantity': 2}
        )

        self.dish.delete()

        response = self.client.get(reverse('cart_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_invalid_dish_id_is_removed_from_session(self):
        session = self.client.session
        session['cart'] = {
            'invalid': {'quantity': 2}
        }
        session.save()

        response = self.client.get(reverse('cart_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_negative_quantity_in_session_is_removed(self):
        session = self.client.session
        session['cart'] = {
            str(self.dish.id): {'quantity': -2}
        }
        session.save()

        response = self.client.get(reverse('cart_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_invalid_cart_item_structure_is_removed(self):
        session = self.client.session
        session['cart'] = {
            str(self.dish.id): {}
        }
        session.save()

        response = self.client.get(reverse('cart_detail'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_add_rejects_negative_quantity(self):
        cart = Cart(self.request)

        cart.add(self.dish, quantity=-1)

        self.assertEqual(len(cart), 0)


    def test_add_rejects_zero_quantity(self):
        cart = Cart(self.request)

        cart.add(self.dish, quantity=0)

        self.assertEqual(len(cart), 0)


    def test_add_rejects_non_integer_quantity(self):
        cart = Cart(self.request)

        cart.add(self.dish, quantity=1.5)

        self.assertEqual(len(cart), 0)

    def test_add_deleted_dish_returns_404(self):
        dish_id = self.dish.id
        self.dish.delete()

        response = self.client.post(
            reverse('cart_add', args=[dish_id]),
            {'quantity': 1},
        )

        self.assertEqual(response.status_code, 404)


    def test_update_deleted_dish_returns_404(self):
        dish_id = self.dish.id
        self.dish.delete()

        response = self.client.post(
            reverse('cart_update', args=[dish_id]),
            {'quantity': 2},
        )

        self.assertEqual(response.status_code, 404)


    def test_remove_deleted_dish_returns_404(self):
        dish_id = self.dish.id
        self.dish.delete()

        response = self.client.post(
            reverse('cart_remove', args=[dish_id]),
        )

        self.assertEqual(response.status_code, 404)