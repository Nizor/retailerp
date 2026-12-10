from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


class TenantAccessMixin(LoginRequiredMixin):
    allow_anonymous = False
    required_feature = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            if self.allow_anonymous:
                return super().dispatch(request, *args, **kwargs)
            return self.handle_no_permission()

        profile = getattr(request.user, "profile", None)
        if profile is None or profile.organization_id is None:
            raise PermissionDenied("Your account is not assigned to a business.")

        self.organization = profile.organization
        self.subscription = getattr(self.organization, "subscription", None)
        if self.subscription is None:
            return redirect("billing:overview")
        local_billing_bypass = (
            settings.DEBUG
            and not settings.PAYSTACK_SECRET_KEY
            and self.subscription.current_period_end is None
        )
        if not self.subscription.can_access and not local_billing_bypass:
            return redirect("billing:overview")

        if (
            self.required_feature
            and not self.subscription.has_feature(self.required_feature)
        ):
            raise PermissionDenied("This feature is not included in your plan.")

        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and not self.subscription.can_write
            and not local_billing_bypass
        ):
            return redirect("billing:overview")

        return super().dispatch(request, *args, **kwargs)


class TenantObjectMixin:
    def get_queryset(self):
        return super().get_queryset().filter(organization=self.organization)

    def form_valid(self, form):
        if hasattr(form.instance, "organization_id"):
            form.instance.organization = self.organization
        return super().form_valid(form)
