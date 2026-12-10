from django.contrib.auth.models import User
from django.db import models


class ExpenseCategory(models.Model):
    organization = models.ForeignKey(
        "users.Organization",
        on_delete=models.CASCADE,
        related_name="expense_categories",
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "Expense categories"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"], name="unique_expense_category_per_org"
            )
        ]

    def __str__(self):
        return self.name


class Expense(models.Model):
    organization = models.ForeignKey(
        "users.Organization",
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    category = models.ForeignKey(
        ExpenseCategory, on_delete=models.PROTECT, related_name="expenses"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    description = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["date"]),
            models.Index(fields=["category"]),
        ]

    def __str__(self):
        return f"{self.date} - {self.category.name}: {self.amount}"
