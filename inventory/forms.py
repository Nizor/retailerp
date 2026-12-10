# inventory/forms.py
from decimal import Decimal

from django import forms

from .models import Category, Group, Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "sku",
            "barcode",
            "category",
            "group",
            "cost",
            "markup_percentage",
            "auto_price_from_markup",
            "price",
            "stock",
            "reorder_level",
            "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "sku": forms.TextInput(attrs={"class": "form-control"}),
            "barcode": forms.TextInput(attrs={"class": "form-control"}),
            "price": forms.NumberInput(attrs={"class": "form-control"}),
            "cost": forms.NumberInput(attrs={"class": "form-control"}),
            "markup_percentage": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01"}
            ),
            "stock": forms.NumberInput(attrs={"class": "form-control"}),
            "reorder_level": forms.NumberInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        self.fields["markup_percentage"].required = False
        if organization is not None:
            self.fields["category"].queryset = Category.objects.filter(
                organization=organization
            )
            self.fields["group"].queryset = Group.objects.filter(
                organization=organization
            )
        if "category" in self.data:
            try:
                category_id = int(self.data.get("category"))
                self.fields["group"].queryset = Group.objects.filter(
                    category_id=category_id, organization=organization
                )
            except (ValueError, TypeError):
                pass
        elif self.instance.pk:
            self.fields["group"].queryset = Group.objects.filter(
                category=self.instance.category,
                organization=organization,
            )

    def clean_markup_percentage(self):
        return self.cleaned_data.get("markup_percentage") or Decimal("0.00")

    def clean_sku(self):
        sku = self.cleaned_data["sku"]
        products = Product.objects.filter(
            organization=self.organization,
            sku=sku,
        )
        if self.instance.pk:
            products = products.exclude(pk=self.instance.pk)
        if products.exists():
            raise forms.ValidationError(
                "A product with this SKU already exists in your business."
            )
        return sku

    def clean_barcode(self):
        barcode = self.cleaned_data.get("barcode")
        if not barcode:
            return barcode
        products = Product.objects.filter(
            organization=self.organization,
            barcode=barcode,
        )
        if self.instance.pk:
            products = products.exclude(pk=self.instance.pk)
        if products.exists():
            raise forms.ValidationError(
                "A product with this barcode already exists in your business."
            )
        return barcode
