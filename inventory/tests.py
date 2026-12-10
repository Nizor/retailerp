from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from billing.models import Subscription
from users.models import Organization

from .models import Category, Group, Product


@override_settings(DEBUG=True, PAYSTACK_SECRET_KEY="")
class ProductCreateViewTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            name="Product Shop", slug="product-shop"
        )
        Subscription.objects.create(organization=self.organization)
        self.user = User.objects.create_user(
            username="product-owner", password="test-password"
        )
        self.user.profile.organization = self.organization
        self.user.profile.role = "owner"
        self.user.profile.save(update_fields=["organization", "role"])
        self.category = Category.objects.create(
            organization=self.organization, name="Beverages"
        )
        self.group = Group.objects.create(
            organization=self.organization,
            category=self.category,
            name="Tea",
        )
        self.client.force_login(self.user)

    def product_data(self, **overrides):
        data = {
            "name": "Green Tea",
            "sku": "TEA-001",
            "barcode": "",
            "category": str(self.category.pk),
            "group": str(self.group.pk),
            "cost": "10.00",
            "markup_percentage": "25.00",
            "auto_price_from_markup": "on",
            "price": "0.00",
            "stock": "12",
            "reorder_level": "3",
            "is_active": "on",
        }
        data.update(overrides)
        return data

    def test_product_form_page_loads_for_business_owner(self):
        response = self.client.get(reverse("inventory:product_add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add New Product")

    def test_create_assigns_tenant_generates_barcode_and_calculates_price(self):
        response = self.client.post(
            reverse("inventory:product_add"), self.product_data()
        )

        product = Product.objects.get(sku="TEA-001")
        self.assertRedirects(response, reverse("inventory:product_list"))
        self.assertEqual(product.organization, self.organization)
        self.assertEqual(product.price, Decimal("12.50"))
        self.assertTrue(product.barcode)

    def test_create_treats_blank_markup_as_zero(self):
        response = self.client.post(
            reverse("inventory:product_add"),
            self.product_data(markup_percentage=""),
        )

        self.assertRedirects(response, reverse("inventory:product_list"))
        product = Product.objects.get(sku="TEA-001")
        self.assertEqual(product.markup_percentage, Decimal("0.00"))
        self.assertEqual(product.price, Decimal("10.00"))

    def test_create_rejects_another_tenants_category(self):
        other_organization = Organization.objects.create(
            name="Other Shop", slug="other-product-shop"
        )
        other_category = Category.objects.create(
            organization=other_organization, name="Beverages"
        )

        response = self.client.post(
            reverse("inventory:product_add"),
            self.product_data(category=str(other_category.pk)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="TEA-001").exists())
        self.assertIn("Select a valid choice", response.content.decode())

    def test_create_rejects_another_tenants_group(self):
        other_organization = Organization.objects.create(
            name="Other Shop", slug="other-group-shop"
        )
        other_category = Category.objects.create(
            organization=other_organization, name="Beverages"
        )
        other_group = Group.objects.create(
            organization=other_organization,
            category=other_category,
            name="Tea",
        )

        response = self.client.post(
            reverse("inventory:product_add"),
            self.product_data(group=str(other_group.pk)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="TEA-001").exists())
        self.assertIn("Select a valid choice", response.content.decode())

    def test_create_rejects_duplicate_sku_within_business(self):
        Product.objects.create(
            organization=self.organization,
            name="Existing Tea",
            sku="TEA-001",
            category=self.category,
            cost=Decimal("5.00"),
            price=Decimal("6.00"),
        )

        response = self.client.post(
            reverse("inventory:product_add"), self.product_data()
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.filter(sku="TEA-001").count(), 1)

    def test_create_allows_same_sku_in_another_business(self):
        other_organization = Organization.objects.create(
            name="Other Shop", slug="sku-other-shop"
        )
        other_category = Category.objects.create(
            organization=other_organization, name="Beverages"
        )
        Product.objects.create(
            organization=other_organization,
            name="Other Tea",
            sku="TEA-001",
            category=other_category,
            cost=Decimal("5.00"),
            price=Decimal("6.00"),
        )

        response = self.client.post(
            reverse("inventory:product_add"), self.product_data()
        )

        self.assertRedirects(response, reverse("inventory:product_list"))
        self.assertEqual(Product.objects.filter(sku="TEA-001").count(), 2)

    def test_create_rejects_duplicate_barcode_within_business(self):
        Product.objects.create(
            organization=self.organization,
            name="Existing Tea",
            sku="TEA-002",
            barcode="123456789",
            category=self.category,
            cost=Decimal("5.00"),
            price=Decimal("6.00"),
        )

        response = self.client.post(
            reverse("inventory:product_add"),
            self.product_data(barcode="123456789"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.filter(barcode="123456789").count(), 1)
