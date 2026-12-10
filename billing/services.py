import json
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import PaystackPlan, PaymentAttempt, Subscription
from .plans import ANNUAL_BILLING_PERIODS, PLANS


class BillingError(Exception):
    pass


def annual_amount_kobo(tier, seats):
    if tier not in PLANS or not 1 <= seats <= 100:
        raise BillingError("Choose a valid plan and a seat count from 1 to 100.")
    monthly_naira = PLANS[tier]["monthly_price_ngn"]
    return monthly_naira * seats * ANNUAL_BILLING_PERIODS * 100


def paystack_request(method, path, payload=None):
    if not settings.PAYSTACK_SECRET_KEY:
        raise BillingError("Paystack billing is not configured.")

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{settings.PAYSTACK_API_BASE_URL}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise BillingError("Paystack could not complete the billing request.") from exc
    except (
        URLError,
        TimeoutError,
        json.JSONDecodeError,
        UnicodeDecodeError,
    ) as exc:
        raise BillingError("Paystack is temporarily unavailable.") from exc

    if not isinstance(result, dict):
        raise BillingError("Paystack returned an invalid response.")
    if not result.get("status") or not isinstance(result.get("data"), dict):
        raise BillingError(result.get("message", "Paystack returned an invalid response."))
    return result["data"]


def get_paystack_plan(tier, seats):
    amount = annual_amount_kobo(tier, seats)
    plan = PaystackPlan.objects.filter(
        tier=tier, seats=seats, amount_kobo=amount
    ).first()
    if plan:
        return plan

    data = paystack_request(
        "POST",
        "/plan",
        {
            "name": f"Retail ERP {PLANS[tier]['name']} {seats} seats annual",
            "interval": "annually",
            "amount": amount,
            "currency": "NGN",
        },
    )
    plan_code = data.get("plan_code")
    if not plan_code:
        raise BillingError("Paystack did not return an annual plan code.")
    try:
        return PaystackPlan.objects.create(
            tier=tier,
            seats=seats,
            amount_kobo=amount,
            plan_code=plan_code,
        )
    except IntegrityError:
        return PaystackPlan.objects.get(
            tier=tier, seats=seats, amount_kobo=amount
        )


def begin_subscription(organization, email, tier, seats, callback_url):
    amount = annual_amount_kobo(tier, seats)
    plan = get_paystack_plan(tier, seats)
    attempt = PaymentAttempt.objects.create(
        organization=organization,
        paystack_plan=plan,
        reference=uuid4().hex,
        tier=tier,
        seats=seats,
        amount_kobo=amount,
    )
    subscription, _ = Subscription.objects.get_or_create(organization=organization)
    subscription.billing_email = email
    subscription.paystack_plan = plan
    subscription.save(
        update_fields=["billing_email", "paystack_plan", "updated_at"]
    )
    try:
        data = paystack_request(
            "POST",
            "/transaction/initialize",
            {
                "email": email,
                "plan": plan.plan_code,
                "reference": attempt.reference,
                "callback_url": callback_url,
                "metadata": {
                    "organization_id": organization.pk,
                    "payment_attempt_id": attempt.pk,
                },
            },
        )
    except BillingError:
        attempt.status = "failed"
        attempt.save(update_fields=["status"])
        raise

    authorization_url = data.get("authorization_url")
    if not authorization_url:
        attempt.status = "failed"
        attempt.save(update_fields=["status"])
        raise BillingError("Paystack did not return a checkout URL.")
    return attempt, authorization_url


def _next_year(start):
    try:
        return start.replace(year=start.year + 1)
    except ValueError:
        return start.replace(year=start.year + 1, month=2, day=28)


def _parse_provider_date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def apply_successful_payment(attempt, data):
    if (
        data.get("status") != "success"
        or data.get("reference") != attempt.reference
        or data.get("amount") != attempt.amount_kobo
        or data.get("currency") != "NGN"
    ):
        PaymentAttempt.objects.filter(pk=attempt.pk).exclude(status="success").update(
            status="failed"
        )
        raise BillingError("The payment does not match the selected annual plan.")

    with transaction.atomic():
        attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.status == "success":
            return
        now = timezone.now()
        attempt.status = "success"
        attempt.paid_at = now
        attempt.save(update_fields=["status", "paid_at"])

        provider_subscription = data.get("subscription")
        if not isinstance(provider_subscription, dict):
            provider_subscription = {}
        subscription = Subscription.objects.select_for_update().get(
            organization=attempt.organization
        )
        subscription.tier = attempt.tier
        subscription.seats = attempt.seats
        subscription.status = "active"
        subscription.current_period_start = now
        subscription.current_period_end = _parse_provider_date(
            provider_subscription.get("next_payment_date")
        ) or _next_year(now)
        customer = data.get("customer") or {}
        if not isinstance(customer, dict):
            customer = {}
        if customer.get("customer_code"):
            subscription.paystack_customer_code = customer["customer_code"]
        if provider_subscription.get("subscription_code"):
            subscription.paystack_subscription_code = provider_subscription[
                "subscription_code"
            ]
        subscription.paystack_plan = attempt.paystack_plan
        subscription.save()


def verify_payment(reference):
    return paystack_request("GET", f"/transaction/verify/{reference}")


def apply_subscription_event(event, data):
    provider_subscription = data.get("subscription") or {}
    if not isinstance(provider_subscription, dict):
        provider_subscription = {}
    subscription_code = (
        provider_subscription.get("subscription_code")
        or data.get("subscription_code")
    )
    subscription = None
    if subscription_code:
        subscription = Subscription.objects.filter(
            paystack_subscription_code=subscription_code
        ).first()
    if subscription is None:
        customer = data.get("customer") or {}
        customer_email = customer.get("email") if isinstance(customer, dict) else None
        customer_code = (
            customer.get("customer_code") if isinstance(customer, dict) else None
        )
        if customer_code:
            subscription = Subscription.objects.filter(
                paystack_customer_code=customer_code
            ).first()
        provider_plan = data.get("plan") or provider_subscription.get("plan") or {}
        plan_code = provider_plan.get("plan_code") if isinstance(provider_plan, dict) else None
        if subscription is None and customer_email and plan_code:
            matches = Subscription.objects.filter(
                billing_email__iexact=customer_email,
                paystack_plan__plan_code=plan_code,
            )
            if matches.count() == 1:
                subscription = matches.first()
    if subscription is None:
        return

    if subscription_code and not subscription.paystack_subscription_code:
        subscription.paystack_subscription_code = subscription_code
    if event == "subscription.create":
        subscription.status = "active"
        subscription.current_period_start = timezone.now()
        subscription.current_period_end = _parse_provider_date(
            provider_subscription.get("next_payment_date")
            or data.get("next_payment_date")
        ) or _next_year(timezone.now())
    elif event == "invoice.payment_failed":
        subscription.status = "past_due"
    elif event in {"subscription.disable", "subscription.not_renew"}:
        subscription.status = "cancelled"
    elif event == "invoice.update":
        if data.get("status") == "success":
            subscription.status = "active"
            subscription.current_period_start = timezone.now()
            subscription.current_period_end = _parse_provider_date(
                provider_subscription.get("next_payment_date")
                or data.get("next_payment_date")
            ) or _next_year(timezone.now())
    subscription.save()


def features_for_tier(tier):
    if tier not in PLANS:
        return ()
    return PLANS[tier]["features"]
