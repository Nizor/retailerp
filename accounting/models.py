from django.conf import settings
from django.db import models


class LedgerEntry(models.Model):
    TRANSACTION_TYPES = (
        ("sale", "Sale"),
        ("purchase", "Purchase"),
        ("expense", "Expense"),
        ("payment", "Payment"),
    )
    organization = models.ForeignKey(
        "users.Organization",
        on_delete=models.CASCADE,
        related_name="ledger_entries",
    )
    date = models.DateField(auto_now_add=True)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    transaction_type = models.CharField(max_length=10, choices=TRANSACTION_TYPES)
    reference_id = models.PositiveIntegerField(
        null=True, blank=True
    )  # ID of related transaction
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["-date"]
        indexes = [
            models.Index(fields=["date"]),
            models.Index(fields=["transaction_type"]),
        ]
