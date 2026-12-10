import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import TemplateView
from users.models import UserProfile

from .models import PaymentAttempt, Subscription
from .plans import PLANS
from .services import (
    BillingError,
    apply_successful_payment,
    apply_subscription_event,
    begin_subscription,
    verify_payment,
)

logger = logging.getLogger(__name__)

FEATURE_LABELS = {
    "sales": "Point of sale and sales",
    "inventory": "Products and inventory",
    "purchases": "Purchasing",
    "customers": "Customers",
    "suppliers": "Suppliers",
    "expenses": "Expense tracking",
    "accounting": "Accounting ledger",
    "reports": "Reports and analytics",
}


class BillingAccountMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        profile = getattr(request.user, "profile", None)
        if profile is None or profile.organization_id is None:
            raise PermissionDenied("Your account is not assigned to a business.")
        self.profile = profile
        self.organization = profile.organization
        self.subscription, _ = Subscription.objects.get_or_create(
            organization=self.organization
        )
        return super().dispatch(request, *args, **kwargs)


class BillingAdminMixin(BillingAccountMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            profile = getattr(request.user, "profile", None)
            if profile and profile.role not in {"owner", "admin"}:
                raise PermissionDenied("Only business owners can manage billing.")
        return super().dispatch(request, *args, **kwargs)


class BillingOverviewView(BillingAccountMixin, TemplateView):
    template_name = "billing/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["plans"] = [
            {
                "key": key,
                **plan,
                "annual_price_ngn": plan["monthly_price_ngn"] * 12,
                "feature_labels": [FEATURE_LABELS[item] for item in plan["features"]],
            }
            for key, plan in PLANS.items()
        ]
        context["billing_configured"] = bool(settings.PAYSTACK_SECRET_KEY)
        context["member_count"] = UserProfile.objects.filter(
            organization=self.organization, user__is_active=True
        ).count()
        context["readonly"] = (
            self.subscription.can_access and not self.subscription.can_write
        )
        context["current_paid_period"] = (
            self.subscription.current_period_end is not None
            and self.subscription.current_period_end > timezone.now()
        )
        return context


class BillingCheckoutView(BillingAdminMixin, View):
    def post(self, request):
        tier = request.POST.get("tier", "")
        try:
            seats = int(request.POST.get("seats", ""))
        except (TypeError, ValueError):
            messages.error(request, "Enter a valid number of user seats.")
            return redirect("billing:overview")

        if tier not in PLANS or not 1 <= seats <= 100:
            messages.error(request, "Choose a valid plan and 1 to 100 user seats.")
            return redirect("billing:overview")

        member_count = UserProfile.objects.filter(
            organization=self.organization, user__is_active=True
        ).count()
        if seats < member_count:
            messages.error(
                request,
                f"This business already has {member_count} active users. "
                "Purchase at least that many seats.",
            )
            return redirect("billing:overview")

        if (
            self.subscription.current_period_end
            and self.subscription.current_period_end > timezone.now()
        ):
            messages.error(
                request,
                "Your current annual subscription is still active. "
                "Plan changes are not available during the paid term.",
            )
            return redirect("billing:overview")

        email = request.POST.get("email", "").strip()
        if not email:
            messages.error(request, "Enter a billing email address.")
            return redirect("billing:overview")

        try:
            _, authorization_url = begin_subscription(
                self.organization,
                email,
                tier,
                seats,
                request.build_absolute_uri(reverse("billing:callback")),
            )
        except BillingError as exc:
            logger.warning("Subscription checkout could not start: %s", exc)
            messages.error(request, str(exc))
            return redirect("billing:overview")
        return redirect(authorization_url)


class BillingCallbackView(BillingAccountMixin, View):
    def get(self, request):
        reference = request.GET.get("reference")
        if not reference:
            messages.error(request, "Payment reference is missing.")
            return redirect("billing:overview")
        attempt = PaymentAttempt.objects.filter(
            organization=self.organization, reference=reference
        ).first()
        if attempt is None:
            messages.error(request, "This payment is not associated with your business.")
            return redirect("billing:overview")
        try:
            data = verify_payment(reference)
            apply_successful_payment(attempt, data)
        except BillingError as exc:
            logger.warning("Payment verification failed for reference %s: %s", reference, exc)
            messages.error(request, str(exc))
            return redirect("billing:overview")
        messages.success(
            request,
            "Payment verified. Your annual subscription is now active.",
        )
        return redirect("billing:overview")


@method_decorator(csrf_exempt, name="dispatch")
class PaystackWebhookView(View):
    http_method_names = ["post"]

    def post(self, request):
        secret = settings.PAYSTACK_SECRET_KEY
        if not secret:
            return HttpResponse("Billing is not configured.", status=503)
        signature = request.headers.get("x-paystack-signature", "")
        expected = hmac.new(
            secret.encode("utf-8"), request.body, hashlib.sha512
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return HttpResponse("Invalid signature.", status=403)
        try:
            payload = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return HttpResponse("Invalid JSON.", status=400)
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            return HttpResponse("Invalid event payload.", status=400)

        event = payload.get("event")
        data = payload["data"]
        if event == "charge.success":
            reference = data.get("reference")
            attempt = PaymentAttempt.objects.filter(reference=reference).first()
            if attempt:
                try:
                    apply_successful_payment(attempt, data)
                except BillingError as exc:
                    logger.error("Paystack payment webhook rejected: %s", exc)
                    return HttpResponse("Payment verification failed.", status=400)
            else:
                apply_subscription_event("invoice.update", data)
        elif event in {
            "subscription.create",
            "invoice.payment_failed",
            "subscription.disable",
            "subscription.not_renew",
            "invoice.update",
        }:
            apply_subscription_event(event, data)
        return JsonResponse({"received": True})
