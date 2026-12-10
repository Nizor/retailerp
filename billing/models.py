from django.db import models
from django.utils import timezone

from .plans import PLANS, SUBSCRIPTION_GRACE_DAYS


class PaystackPlan(models.Model):
    tier = models.CharField(
        max_length=20, choices=[(key, value["name"]) for key, value in PLANS.items()]
    )
    seats = models.PositiveSmallIntegerField()
    amount_kobo = models.PositiveBigIntegerField()
    plan_code = models.CharField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tier", "seats", "amount_kobo"],
                name="unique_paystack_price_per_tier_seats",
            )
        ]

    def __str__(self):
        return f"{self.tier} ({self.seats} seats)"


class Subscription(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending payment"),
        ("active", "Active"),
        ("past_due", "Past due"),
        ("cancelled", "Cancelled"),
    )
    organization = models.OneToOneField(
        "users.Organization", on_delete=models.CASCADE, related_name="subscription"
    )
    tier = models.CharField(
        max_length=20,
        choices=[(key, value["name"]) for key, value in PLANS.items()],
        default="standard",
    )
    seats = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="pending")
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    billing_email = models.EmailField(blank=True)
    paystack_customer_code = models.CharField(max_length=100, blank=True)
    paystack_plan = models.ForeignKey(
        PaystackPlan, null=True, blank=True, on_delete=models.SET_NULL
    )
    paystack_subscription_code = models.CharField(max_length=100, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def grace_ends_at(self):
        if self.current_period_end is None:
            return None
        from datetime import timedelta

        return self.current_period_end + timedelta(days=SUBSCRIPTION_GRACE_DAYS)

    @property
    def can_access(self):
        return self.current_period_end is not None

    @property
    def can_write(self):
        grace_end = self.grace_ends_at
        return grace_end is not None and timezone.now() <= grace_end

    @property
    def in_grace_period(self):
        grace_end = self.grace_ends_at
        return (
            self.current_period_end is not None
            and self.current_period_end < timezone.now()
            and grace_end is not None
            and timezone.now() <= grace_end
        )

    def has_feature(self, feature):
        return feature in PLANS[self.tier]["features"]

    def __str__(self):
        return f"{self.organization}: {self.get_tier_display()} ({self.status})"


class PaymentAttempt(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("success", "Success"),
        ("failed", "Failed"),
    )
    organization = models.ForeignKey(
        "users.Organization", on_delete=models.CASCADE, related_name="payment_attempts"
    )
    paystack_plan = models.ForeignKey(
        PaystackPlan, on_delete=models.PROTECT, related_name="payment_attempts"
    )
    reference = models.CharField(max_length=100, unique=True)
    tier = models.CharField(
        max_length=20, choices=[(key, value["name"]) for key, value in PLANS.items()]
    )
    seats = models.PositiveSmallIntegerField()
    amount_kobo = models.PositiveBigIntegerField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference
