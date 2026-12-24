from django.contrib.auth.models import AnonymousUser
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .decorators import user_has_role, role_required


User = get_user_model()


class UserHasRoleTests(TestCase):

    def setUp(self):
        self.client_user = User.objects.create_user(
            username="role_client",
            password="testpass123",
            role="client",
        )

        self.manager = User.objects.create_user(
            username="role_manager",
            password="testpass123",
            role="manager",
        )

        self.cook = User.objects.create_user(
            username="role_cook",
            password="testpass123",
            role="cook",
        )

        self.superuser = User.objects.create_superuser(
            username="role_superuser",
            password="testpass123",
            email="superuser@example.com",
        )

    def test_new_user_has_client_role_by_default(self):
        user = User.objects.create_user(
            username="default_role",
            password="testpass123",
        )

        self.assertEqual(user.role, "client")

    def test_user_has_matching_role(self):
        self.assertTrue(user_has_role(self.manager, "manager"))
        self.assertTrue(user_has_role(self.cook, "cook"))

    def test_user_without_matching_role_is_denied(self):
        self.assertFalse(user_has_role(self.client_user, "manager"))

    def test_anonymous_user_has_no_role(self):
        self.assertFalse(user_has_role(AnonymousUser(), "manager"))

    def test_superuser_has_access_to_every_role(self):
        self.assertTrue(user_has_role(self.superuser, "manager"))
        self.assertTrue(user_has_role(self.superuser, "cook"))
        self.assertTrue(user_has_role(self.superuser, "client"))


class RoleRequiredTests(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

        self.manager = User.objects.create_user(
            username="decorator_manager",
            password="testpass123",
            role="manager",
        )

        self.client_user = User.objects.create_user(
            username="decorator_client",
            password="testpass123",
            role="client",
        )

    def protected_view(self, request):
        return HttpResponse("Access granted")

    def test_user_with_allowed_role_can_access_view(self):
        decorated_view = role_required("manager")(self.protected_view)

        request = self.factory.get("/")
        request.user = self.manager

        response = decorated_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"Access granted")

    def test_user_without_allowed_role_gets_403(self):
        decorated_view = role_required("manager")(self.protected_view)

        request = self.factory.get("/")
        request.user = self.client_user

        with self.assertRaises(PermissionDenied):
            decorated_view(request)

    def test_anonymous_user_is_redirected_to_login(self):
        decorated_view = role_required("manager")(self.protected_view)

        request = self.factory.get("/")
        request.user = AnonymousUser()

        response = decorated_view(request)

        self.assertEqual(response.status_code, 302)
        self.assertIn(
            reverse("login"),
            response.url,
        )
