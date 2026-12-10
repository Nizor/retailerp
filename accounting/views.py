from django.db.models import Sum
from django.views.generic import TemplateView
from users.tenancy import TenantAccessMixin

from .models import LedgerEntry


class LedgerView(TenantAccessMixin, TemplateView):
    template_name = "accounting/ledger.html"
    required_feature = "accounting"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        entries = LedgerEntry.objects.filter(
            organization=self.organization
        ).select_related("user")
        context["entries"] = entries
        context["sales_total"] = (
            entries.filter(transaction_type="sale").aggregate(total=Sum("amount"))[
                "total"
            ]
            or 0
        )
        context["purchase_total"] = (
            entries.filter(transaction_type="purchase").aggregate(total=Sum("amount"))[
                "total"
            ]
            or 0
        )
        context["expense_total"] = (
            entries.filter(transaction_type="expense").aggregate(total=Sum("amount"))[
                "total"
            ]
            or 0
        )
        return context
