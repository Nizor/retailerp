from decimal import Decimal

from accounting.models import LedgerEntry
from django.contrib.auth.models import User
from django.test import TestCase
from inventory.models import Category, Product
from sales.models import Transaction
from sales.services import POSService
from users.models import Organization


class POSServiceTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            name="Test Shop", slug="test-shop"
        )
        self.user = User.objects.create_user(username="cashier", password="secret")
        self.user.profile.organization = self.organization
        self.user.profile.save(update_fields=["organization"])
        category = Category.objects.create(
            organization=self.organization, name="General"
        )
        self.product = Product.objects.create(
            organization=self.organization,
            name="Test Product",
            sku="TEST-001",
            category=category,
            cost=Decimal("4.00"),
            price=Decimal("5.00"),
            stock=10,
            auto_price_from_markup=False,
        )

    def test_checkout_updates_stock_creates_sale_and_ledger_entry(self):
        sale = POSService.process_checkout(
            {str(self.product.id): 2},
            self.user,
            self.organization,
        )

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)
        self.assertEqual(sale.total, Decimal("10.00"))
        self.assertEqual(sale.items.count(), 1)
        self.assertTrue(
            LedgerEntry.objects.filter(
                transaction_type="sale", reference_id=sale.id
            ).exists()
        )

    def test_checkout_rejects_insufficient_stock_without_creating_sale(self):
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            POSService.process_checkout(
                {str(self.product.id): 11},
                self.user,
                self.organization,
            )

        self.assertFalse(Transaction.objects.exists())

    def test_checkout_cannot_use_another_business_product(self):
        other_organization = Organization.objects.create(
            name="Other Shop", slug="other-shop"
        )
        other_category = Category.objects.create(
            organization=other_organization, name="General"
        )
        other_product = Product.objects.create(
            organization=other_organization,
            name="Private Product",
            sku="PRIVATE-001",
            category=other_category,
            cost=Decimal("3.00"),
            price=Decimal("4.00"),
            stock=10,
            auto_price_from_markup=False,
        )

        with self.assertRaisesRegex(ValueError, "no longer available"):
            POSService.process_checkout(
                {str(other_product.id): 1},
                self.user,
                self.organization,
            )

        self.assertFalse(Transaction.objects.exists())
