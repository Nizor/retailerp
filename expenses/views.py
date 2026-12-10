from accounting.models import LedgerEntry
from django.contrib import messages
from django.db import transaction
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView
from users.tenancy import TenantAccessMixin, TenantObjectMixin

from .forms import ExpenseCategoryForm, ExpenseForm
from .models import Expense, ExpenseCategory


class ExpenseListView(TenantObjectMixin, TenantAccessMixin, ListView):
    model = Expense
    template_name = "expenses/expense_list.html"
    context_object_name = "expenses"
    paginate_by = 20
    required_feature = "expenses"

    def get_queryset(self):
        queryset = super().get_queryset().select_related("category")
        category = self.request.GET.get("category")
        if category:
            queryset = queryset.filter(category_id=category)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["categories"] = ExpenseCategory.objects.filter(
            organization=self.organization
        )
        return context


class ExpenseCreateView(TenantObjectMixin, TenantAccessMixin, CreateView):
    model = Expense
    form_class = ExpenseForm
    template_name = "expenses/expense_form.html"
    success_url = reverse_lazy("expenses:list")
    required_feature = "expenses"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["organization"] = self.organization
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            expense = form.save(commit=False)
            expense.organization = self.organization
            expense.created_by = self.request.user
            expense.save()
            # Create ledger entry
            LedgerEntry.objects.create(
                organization=self.organization,
                description=expense.description,
                amount=expense.amount,
                transaction_type="expense",
                reference_id=expense.id,
                user=self.request.user,
            )
        messages.success(self.request, "Expense recorded successfully.")
        return super().form_valid(form)


class ExpenseUpdateView(TenantObjectMixin, TenantAccessMixin, UpdateView):
    model = Expense
    form_class = ExpenseForm
    template_name = "expenses/expense_form.html"
    success_url = reverse_lazy("expenses:list")
    required_feature = "expenses"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["organization"] = self.organization
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, "Expense updated successfully.")
        return super().form_valid(form)


class ExpenseDeleteView(TenantObjectMixin, TenantAccessMixin, DeleteView):
    model = Expense
    template_name = "expenses/expense_confirm_delete.html"
    success_url = reverse_lazy("expenses:list")
    required_feature = "expenses"

    def delete(self, request, *args, **kwargs):
        expense = self.get_object()
        # Delete corresponding ledger entry (optional)
        LedgerEntry.objects.filter(
            organization=self.organization,
            transaction_type="expense",
            reference_id=expense.id,
        ).delete()
        messages.success(request, "Expense deleted.")
        return super().delete(request, *args, **kwargs)


# Optional: Category management
class ExpenseCategoryListView(TenantObjectMixin, TenantAccessMixin, ListView):
    model = ExpenseCategory
    template_name = "expenses/category_list.html"
    context_object_name = "categories"
    required_feature = "expenses"


class ExpenseCategoryCreateView(TenantObjectMixin, TenantAccessMixin, CreateView):
    model = ExpenseCategory
    form_class = ExpenseCategoryForm
    template_name = "expenses/category_form.html"
    success_url = reverse_lazy("expenses:category_list")
    required_feature = "expenses"
