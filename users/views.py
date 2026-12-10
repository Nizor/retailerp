from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect
from django.utils.text import slugify
from django.urls import reverse_lazy
from django.views.generic import CreateView, FormView
from billing.models import Subscription
from expenses.models import ExpenseCategory
from inventory.models import Category

from .forms import RegistrationForm
from .models import Organization
from .forms import StaffCreationForm
from .mixins import AdminRequiredMixin
from .models import UserProfile


class RegisterView(CreateView):
    model = User
    form_class = RegistrationForm
    template_name = "users/register.html"
    success_url = reverse_lazy("users:login")

    def form_valid(self, form):
        with transaction.atomic():
            user = form.save(commit=False)
            user.email = form.cleaned_data["email"]
            user.save()
            name = form.cleaned_data["business_name"].strip()
            slug = f"{slugify(name)[:200] or 'retail-business'}-{uuid4().hex[:8]}"
            organization = Organization.objects.create(name=name, slug=slug)
            profile = user.profile
            profile.organization = organization
            profile.role = "owner"
            profile.save(update_fields=["organization", "role"])
            Subscription.objects.create(organization=organization)
            Category.objects.create(organization=organization, name="General")
            ExpenseCategory.objects.create(
                organization=organization, name="General"
            )
        self.object = user
        messages.success(
            self.request,
            "Account created. Sign in to choose your annual subscription plan.",
        )
        return redirect(self.get_success_url())


class TeamManagementView(AdminRequiredMixin, FormView):
    form_class = StaffCreationForm
    template_name = "users/team.html"
    success_url = reverse_lazy("users:team")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["members"] = UserProfile.objects.filter(
            organization=self.organization, user__is_active=True
        ).select_related("user")
        context["seat_count"] = self.subscription.seats
        context["member_count"] = context["members"].count()
        return context

    def form_valid(self, form):
        member_count = UserProfile.objects.filter(
            organization=self.organization, user__is_active=True
        ).count()
        if member_count >= self.subscription.seats:
            form.add_error(
                None,
                "All purchased seats are in use. Seat changes are available at renewal.",
            )
            return self.form_invalid(form)
        with transaction.atomic():
            user = form.save(commit=False)
            user.email = form.cleaned_data["email"]
            user.save()
            profile = user.profile
            profile.organization = self.organization
            profile.role = form.cleaned_data["role"]
            profile.save(update_fields=["organization", "role"])
        messages.success(self.request, f"User {user.username} was added.")
        return redirect(self.get_success_url())
