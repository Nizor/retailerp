from datetime import date

from django.db.models import Count, F, Sum
from django.views.generic import ListView, TemplateView
from expenses.models import Expense
from inventory.models import Product
from sales.models import Transaction, TransactionItem
from users.tenancy import TenantAccessMixin, TenantObjectMixin
from billing.plans import PLANS


class DashboardView(TenantAccessMixin, TemplateView):
    template_name = "reports/dashboard.html"
    allow_anonymous = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["plan_options"] = [
            {
                "key": key,
                **plan,
                "annual_price_ngn": plan["monthly_price_ngn"] * 12,
            }
            for key, plan in PLANS.items()
        ]
        if not self.request.user.is_authenticated:
            return context

        context["has_expenses"] = self.subscription.has_feature("expenses")
        today = date.today()

        daily_sales = Transaction.objects.filter(
            organization=self.organization,
            created_at__date=today,
            status="completed",
        ).aggregate(total=Sum("total"), count=Count("id"))
        context["daily_sales_total"] = daily_sales["total"] or 0
        context["daily_sales_count"] = daily_sales["count"] or 0

        # Top products
        top_products = (
            TransactionItem.objects.filter(
                transaction__organization=self.organization,
                product__organization=self.organization,
            )
            .values("product__name")
            .annotate(total_qty=Sum("quantity"))
            .order_by("-total_qty")[:5]
        )
        context["top_products"] = top_products

        low_stock = Product.objects.filter(
            organization=self.organization, stock__lte=F("reorder_level")
        ).only(
            "name",
            "stock",
            "reorder_level",
        )[:10]
        context["low_stock"] = low_stock

        if context["has_expenses"]:
            daily_expenses = Expense.objects.filter(
                organization=self.organization, date=today
            ).aggregate(total=Sum("amount"), count=Count("id"))
            current_month = today.replace(day=1)
            expense_total = (
                Expense.objects.filter(
                    organization=self.organization, date__gte=current_month
                ).aggregate(total=Sum("amount"))["total"]
                or 0
            )
        else:
            daily_expenses = {"total": 0, "count": 0}
            expense_total = 0
        context["daily_expenses_total"] = daily_expenses["total"] or 0
        context["daily_expenses_count"] = daily_expenses["count"] or 0

        context["monthly_expenses_total"] = expense_total
        return context


class ReportIndexView(TenantAccessMixin, TemplateView):
    template_name = "reports/index.html"
    required_feature = "reports"


class DailySalesReportView(TenantObjectMixin, TenantAccessMixin, ListView):
    model = Transaction
    template_name = "reports/daily_sales.html"
    context_object_name = "transactions"
    paginate_by = 20
    required_feature = "reports"

    def get_queryset(self):
        today = date.today()
        return (
            Transaction.objects.filter(
                organization=self.organization,
                created_at__date=today,
                status="completed",
            )
            .select_related("user", "customer")
            .prefetch_related("items")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = date.today()
        total = (
            Transaction.objects.filter(
                organization=self.organization,
                created_at__date=today, status="completed"
            ).aggregate(total=Sum("total"))["total"]
            or 0
        )
        context["daily_total"] = total
        context["date"] = today
        return context
