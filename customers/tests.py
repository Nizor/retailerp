from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from billing.models import Subscription
from users.models import Organization


class CustomerTenantIsolationTests(TestCase):
    def test_customer_from_another_business_is_not_accessible(self):
        first = Organization.objects.create(name="First Shop", slug="first-shop")
        second = Organization.objects.create(name="Second Shop", slug="second-shop")
        user = User.objects.create_user(username="first-owner", password="secret")
        user.profile.organization = first
        user.profile.role = "owner"
        user.profile.save(update_fields=["organization", "role"])
        Subscription.objects.create(
            organization=first,
            status="active",
            current_period_start=timezone.now(),
            current_period_end=timezone.now() + timedelta(days=365),
        )
        from .models import Customer

        customer = Customer.objects.create(organization=second, name="Private customer")
        self.client.force_login(user)

        response = self.client.get(reverse("customers:detail", args=[customer.pk]))

        self.assertEqual(response.status_code, 404)
