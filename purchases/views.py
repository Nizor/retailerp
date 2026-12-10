from accounting.models import LedgerEntry
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView
from users.mixins import ManagerRequiredMixin
from users.tenancy import TenantAccessMixin, TenantObjectMixin

from .forms import PurchaseItemFormSet, PurchaseOrderForm
from .models import PurchaseItem, PurchaseOrder


class PurchaseOrderListView(TenantObjectMixin, TenantAccessMixin, ListView):
    model = PurchaseOrder
    template_name = "purchases/purchase_list.html"
    context_object_name = "orders"
    ordering = ["-order_date"]
    required_feature = "purchases"


class PurchaseOrderCreateView(
    TenantObjectMixin, ManagerRequiredMixin, CreateView
):
    model = PurchaseOrder
    form_class = PurchaseOrderForm
    template_name = "purchases/purchase_form.html"
    success_url = reverse_lazy("purchases:list")
    required_feature = "purchases"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["organization"] = self.organization
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["formset"] = PurchaseItemFormSet(
                self.request.POST, form_kwargs={"organization": self.organization}
            )
        else:
            context["formset"] = PurchaseItemFormSet(
                form_kwargs={"organization": self.organization}
            )
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["formset"]
        with transaction.atomic():
            self.object = form.save(commit=False)
            self.object.organization = self.organization
            self.object.total = 0
            self.object.save()
            if formset.is_valid():
                total = 0
                for item_form in formset:
                    if item_form.cleaned_data and not item_form.cleaned_data.get(
                        "DELETE", False
                    ):
                        item = item_form.save(commit=False)
                        item.order = self.object
                        item.total = item.quantity * item.cost
                        item.save()
                        total += item.total
                self.object.total = total
                self.object.save()
                messages.success(self.request, "Purchase order created successfully.")
                return redirect(self.success_url)
            else:
                self.object.delete()  # rollback
                return self.form_invalid(form)
        return redirect(self.success_url)

    def form_invalid(self, form):
        return self.render_to_response(self.get_context_data(form=form))


class ReceivePurchaseView(TenantObjectMixin, ManagerRequiredMixin, UpdateView):
    model = PurchaseOrder
    fields = []
    template_name = "purchases/receive_confirm.html"
    success_url = reverse_lazy("purchases:list")
    required_feature = "purchases"

    def post(self, request, *args, **kwargs):
        order = self.get_object()
        if order.status == "pending":
            with transaction.atomic():
                order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
                if order.status != "pending":
                    messages.error(request, "Order already received or cancelled.")
                    return redirect(self.success_url)
                for item in order.items.select_related("product").all():
                    product = item.product
                    product.stock += item.quantity
                    product.save()
                order.status = "received"
                order.save()
                LedgerEntry.objects.create(
                    organization=self.organization,
                    description=f"Purchase #{order.id}",
                    amount=order.total,
                    transaction_type="purchase",
                    reference_id=order.id,
                    user=request.user,
                )
            messages.success(
                request, f"Purchase order #{order.id} received. Stock updated."
            )
        else:
            messages.error(request, "Order already received or cancelled.")
        return redirect(self.success_url)
