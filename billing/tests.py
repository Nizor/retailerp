from datetime import timedelta
import hashlib
import hmac
import json

from django.test import RequestFactory
from django.test import TestCase
from django.test import override_settings
from django.utils import timezone

from users.models import Organization

from .models import PaystackPlan, PaymentAttempt, Subscription
from .services import BillingError, annual_amount_kobo, apply_successful_payment
from .views import PaystackWebhookView


class AnnualPlanTests(TestCase):
    def test_prices_are_per_user_and_billed_for_twelve_months(self):
        self.assertEqual(annual_amount_kobo("standard", 2), 19_200_000)
        self.assertEqual(annual_amount_kobo("premium", 1), 12_000_000)
        with self.assertRaises(BillingError):
            annual_amount_kobo("unknown", 1)

    def test_feature_access_matches_selected_plan(self):
        organization = Organization.objects.create(
            name="Feature Shop", slug="feature-shop"
        )
        subscription = Subscription.objects.create(organization=organization)
        self.assertTrue(subscription.has_feature("sales"))
        self.assertFalse(subscription.has_feature("expenses"))
        subscription.tier = "premium"
        self.assertTrue(subscription.has_feature("accounting"))
        self.assertFalse(subscription.has_feature("reports"))
        subscription.tier = "ultimate"
        self.assertTrue(subscription.has_feature("reports"))


class SubscriptionLifecycleTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            name="Billing Shop", slug="billing-shop"
        )
        self.plan = PaystackPlan.objects.create(
            tier="premium",
            seats=2,
            amount_kobo=24_000_000,
            plan_code="PLN_test",
        )
        self.subscription = Subscription.objects.create(
            organization=self.organization
        )
        self.attempt = PaymentAttempt.objects.create(
            organization=self.organization,
            paystack_plan=self.plan,
            reference="test-reference",
            tier="premium",
            seats=2,
            amount_kobo=24_000_000,
        )

    def test_successful_payment_activates_annual_subscription_idempotently(self):
        payment = {
            "status": "success",
            "reference": "test-reference",
            "amount": 24_000_000,
            "currency": "NGN",
            "customer": {"customer_code": "CUS_test"},
        }

        apply_successful_payment(self.attempt, payment)
        self.subscription.refresh_from_db()
        first_period_end = self.subscription.current_period_end

        apply_successful_payment(self.attempt, payment)

        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "active")
        self.assertEqual(self.subscription.tier, "premium")
        self.assertEqual(self.subscription.seats, 2)
        self.assertEqual(self.subscription.paystack_customer_code, "CUS_test")
        self.assertGreater(
            self.subscription.current_period_end,
            timezone.now() + timedelta(days=360),
        )
        self.assertEqual(self.subscription.current_period_end, first_period_end)

    def test_mismatched_payment_does_not_activate_subscription(self):
        with self.assertRaises(BillingError):
            apply_successful_payment(
                self.attempt,
                {
                    "status": "success",
                    "reference": "test-reference",
                    "amount": 1,
                    "currency": "NGN",
                },
            )

        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "pending")
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, "failed")

    def test_successful_payment_handles_malformed_optional_provider_data(self):
        apply_successful_payment(
            self.attempt,
            {
                "status": "success",
                "reference": "test-reference",
                "amount": 24_000_000,
                "currency": "NGN",
                "customer": "unexpected-value",
                "subscription": ["unexpected-value"],
            },
        )

        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "active")
        self.assertEqual(self.subscription.paystack_customer_code, "")
        self.assertGreater(
            self.subscription.current_period_end,
            timezone.now() + timedelta(days=360),
        )

    def test_expired_subscription_is_read_only_after_seven_day_grace(self):
        self.subscription.current_period_end = timezone.now() - timedelta(days=8)
        self.assertTrue(self.subscription.can_access)
        self.assertFalse(self.subscription.can_write)
        self.assertFalse(self.subscription.in_grace_period)

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    def test_paystack_webhook_rejects_invalid_signature(self):
        body = json.dumps({"event": "ignored", "data": {}}).encode()
        request = RequestFactory().post(
            "/billing/paystack/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_PAYSTACK_SIGNATURE="invalid",
        )

        response = PaystackWebhookView.as_view()(request)

        self.assertEqual(response.status_code, 403)

    @override_settings(PAYSTACK_SECRET_KEY="test-secret")
    def test_paystack_webhook_accepts_a_valid_signature(self):
        body = json.dumps({"event": "ignored", "data": {}}).encode()
        signature = hmac.new(
            b"test-secret", body, hashlib.sha512
        ).hexdigest()
        request = RequestFactory().post(
            "/billing/paystack/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_PAYSTACK_SIGNATURE=signature,
        )

        response = PaystackWebhookView.as_view()(request)

        self.assertEqual(response.status_code, 200)
