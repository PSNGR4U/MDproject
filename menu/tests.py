
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from menu.models import Category, Dish


class MenuPermissionsTests(TestCase):

    def setUp(self):
        self.client_user = User.objects.create_user(
            username='permission_client',
            password='testpassword123',
            role=User.Role.CLIENT
        )

        self.cook = User.objects.create_user(
            username='permission_cook',
            password='testpassword123',
            role=User.Role.COOK
        )

        self.manager = User.objects.create_user(
            username='permission_manager',
            password='testpassword123',
            role=User.Role.MANAGER
        )

        self.category = Category.objects.create(name='Pizza')

        self.dish = Dish.objects.create(
            name='Margherita',
            description='Classic pizza',
            price='35.00',
            category=self.category
        )

    def test_client_cannot_add_dish(self):
        self.client.force_login(self.client_user)

        response = self.client.get(reverse('add_dish'))

        self.assertEqual(response.status_code, 403)

    def test_cook_cannot_add_dish(self):
        self.client.force_login(self.cook)

        response = self.client.get(reverse('add_dish'))

        self.assertEqual(response.status_code, 403)

    def test_cook_cannot_edit_dish(self):
        self.client.force_login(self.cook)

        response = self.client.get(
            reverse('edit_dish', args=[self.dish.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_client_cannot_delete_dish(self):
        self.client.force_login(self.client_user)

        response = self.client.post(
            reverse('delete_dish', args=[self.dish.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_cook_cannot_manage_categories(self):
        self.client.force_login(self.cook)

        response = self.client.get(reverse('add_category'))

        self.assertEqual(response.status_code, 403)

    def test_manager_can_add_dish(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse('add_dish'))

        self.assertEqual(response.status_code, 200)

    def test_manager_can_edit_dish(self):
        self.client.force_login(self.manager)

        response = self.client.get(
            reverse('edit_dish', args=[self.dish.pk])
        )

        self.assertEqual(response.status_code, 200)

    def test_manager_can_add_category(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse('add_category'))

        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_cannot_manage_menu(self):
        response = self.client.get(reverse('add_dish'))

        self.assertEqual(response.status_code, 302)
