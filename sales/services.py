from decimal import Decimal

from accounting.models import LedgerEntry
from customers.models import Customer
from django.db import transaction
from inventory.models import Product
from sales.models import Transaction, TransactionItem


class POSService:
    @staticmethod
    @transaction.atomic
    def process_checkout(
        cart_data, user, organization, customer_id=None, payment_method="cash"
    ):
        """Process a cart represented by a mapping of product ID to quantity."""
        if not cart_data:
            raise ValueError("Cart is empty")

        normalized_cart = {}
        for raw_product_id, raw_quantity in cart_data.items():
            try:
                product_id = int(raw_product_id)
                quantity = int(raw_quantity)
            except (TypeError, ValueError):
                raise ValueError("Invalid product or quantity")
            if product_id <= 0 or quantity <= 0:
                raise ValueError("Invalid product or quantity")
            normalized_cart[product_id] = normalized_cart.get(product_id, 0) + quantity

        total = Decimal("0.00")
        items_to_create = []
        products_to_update = []

        product_ids = list(normalized_cart)
        products = list(
            Product.objects.select_for_update().filter(
                id__in=product_ids,
                organization=organization,
                is_active=True,
            )
        )
        found_ids = {product.id for product in products}
        missing_ids = set(product_ids) - found_ids
        if missing_ids:
            raise ValueError("One or more products are no longer available")

        for product in products:
            quantity = normalized_cart[product.id]
            if product.stock < quantity:
                raise ValueError(f"Insufficient stock for {product.name}")
            item_total = product.price * quantity
            total += item_total
            items_to_create.append(
                {
                    "product": product,
                    "quantity": quantity,
                    "price": product.price,
                    "total": item_total,
                }
            )
            product.stock -= quantity
            products_to_update.append(product)

        customer = None
        if customer_id:
            customer = Customer.objects.filter(
                id=customer_id, organization=organization
            ).first()
            if customer is None:
                raise ValueError("Customer no longer exists")

        sale = Transaction.objects.create(
            organization=organization,
            user=user,
            customer=customer,
            total=total,
            tax=Decimal("0.00"),
            discount=Decimal("0.00"),
            payment_method=payment_method,
            status="completed",
        )

        for item in items_to_create:
            TransactionItem.objects.create(
                transaction=sale,
                product=item["product"],
                quantity=item["quantity"],
                price=item["price"],
                total=item["total"],
            )

        Product.objects.bulk_update(products_to_update, ["stock"])

        LedgerEntry.objects.create(
            organization=organization,
            description=f"Sale #{sale.id}",
            amount=total,
            transaction_type="sale",
            reference_id=sale.id,
            user=user,
        )

        return sale
