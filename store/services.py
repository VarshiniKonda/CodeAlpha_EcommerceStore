from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Order, OrderItem, Product


class InsufficientStockError(Exception):
    pass


@transaction.atomic
def place_order(*, user, checkout_data, cart, checkout_token):
    purchased_products = []
    for product_id, quantity in cart.items():
        product = Product.objects.select_for_update().filter(pk=product_id).first()
        if product is None or quantity > product.stock:
            raise InsufficientStockError

        updated = Product.objects.filter(
            pk=product_id,
            stock__gte=quantity,
        ).update(
            stock=F("stock") - quantity,
            updated_at=timezone.now(),
        )
        if updated != 1:
            raise InsufficientStockError
        purchased_products.append((product, quantity))

    total_amount = sum(
        (product.price * quantity for product, quantity in purchased_products),
        Decimal("0.00"),
    )
    order = Order.objects.create(
        user=user,
        customer_name=checkout_data["customer_name"],
        email=checkout_data["email"],
        phone=checkout_data["phone"],
        delivery_address=checkout_data["delivery_address"],
        total_amount=total_amount,
        checkout_token=UUID(checkout_token),
    )
    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                product=product,
                quantity=quantity,
                price=product.price,
            )
            for product, quantity in purchased_products
        ]
    )
    return order
