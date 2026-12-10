from decimal import Decimal

from customers.models import Customer
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView
from inventory.models import Product
from users.mixins import CashierRequiredMixin
from users.tenancy import TenantAccessMixin, TenantObjectMixin

from .models import Transaction
from .services import POSService


class POSView(CashierRequiredMixin, View):
    template_name = "sales/pos.html"
    login_url = "/users/login/"
    required_feature = "sales"

    def get(self, request):
        cart = request.session.get("cart", {})
        product_ids = [int(pid) for pid in cart.keys()]
        products = Product.objects.filter(
            id__in=product_ids, organization=self.organization
        ).only(
            "id", "name", "price"
        )
        cart_items = []
        total = Decimal("0.00")
        for product in products:
            qty = cart[str(product.id)]
            item_total = product.price * qty
            total += item_total
            cart_items.append(
                {
                    "product": product,
                    "quantity": qty,
                    "total": item_total,
                }
            )
        customers = Customer.objects.filter(
            organization=self.organization
        ).only("id", "name")[:100]
        context = {
            "cart_items": cart_items,
            "total": total,
            "products": Product.objects.filter(
                organization=self.organization, is_active=True
            ).only(
                "id", "name", "price", "stock"
            )[:50],
            "customers": customers,
        }
        return render(request, self.template_name, context)

    def post(self, request):
        action = request.POST.get("action")
        product_id = request.POST.get("product_id")
        cart = request.session.get("cart", {})

        if action == "add":
            try:
                quantity = int(request.POST.get("quantity", 1))
            except (TypeError, ValueError):
                quantity = 0
            if quantity <= 0:
                messages.error(request, "Quantity must be a positive number")
                return redirect("sales:pos")
            product = get_object_or_404(
                Product,
                id=product_id,
                organization=self.organization,
                is_active=True,
            )
            cart_quantity = cart.get(str(product_id), 0)
            if product.stock < cart_quantity + quantity:
                messages.error(request, f"Not enough stock for {product.name}")
                return redirect("sales:pos")
            cart[str(product_id)] = cart.get(str(product_id), 0) + quantity
            request.session["cart"] = cart

        elif action == "remove":
            cart.pop(str(product_id), None)
            request.session["cart"] = cart

        elif action == "checkout":
            try:
                customer_id = request.POST.get("customer_id") or None
                payment_method = request.POST.get("payment_method", "cash")
                sale = POSService.process_checkout(
                    cart,
                    request.user,
                    self.organization,
                    customer_id=customer_id,
                    payment_method=payment_method,
                )
                request.session["cart"] = {}
                messages.success(request, f"Sale completed! Transaction #{sale.id}")
                return redirect("sales:receipt", pk=sale.id)
            except ValueError as e:
                messages.error(request, str(e))

        return redirect("sales:pos")


class ReceiptView(TenantObjectMixin, TenantAccessMixin, DetailView):
    model = Transaction
    template_name = "sales/receipt.html"
    context_object_name = "transaction"
    required_feature = "sales"
