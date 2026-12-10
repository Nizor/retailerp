from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class RegisterViewTests(TestCase):
    def test_registration_creates_business_owner_and_pending_subscription(self):
        response = self.client.post(
            reverse("users:register"),
            {
                "business_name": "Corner Shop",
                "email": "owner@example.com",
                "username": "newcashier",
                "password1": "A-strong-test-password-123",
                "password2": "A-strong-test-password-123",
            },
        )

        self.assertRedirects(
            response,
            reverse("users:login"),
            fetch_redirect_response=False,
        )
        user = User.objects.get(username="newcashier")
        self.assertTrue(user.check_password("A-strong-test-password-123"))
        self.assertEqual(user.profile.role, "owner")
        self.assertEqual(user.profile.organization.name, "Corner Shop")
        self.assertEqual(user.profile.organization.subscription.status, "pending")
