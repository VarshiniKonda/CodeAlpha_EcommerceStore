from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Order, OrderItem, Product


class InsufficientStockError(Exception):
    pass


class OrderCancellationNotAllowed(Exception):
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


@transaction.atomic
def cancel_order(*, order):
    order = Order.objects.select_for_update().get(
        pk=order.pk,
        user=order.user,
    )
    cancellable_statuses = (Order.Status.PENDING, Order.Status.CONFIRMED)
    if order.status not in cancellable_statuses:
        raise OrderCancellationNotAllowed

    updated = Order.objects.filter(
        pk=order.pk,
        status__in=cancellable_statuses,
    ).update(status=Order.Status.CANCELLED)
    if updated != 1:
        raise OrderCancellationNotAllowed

    items = list(order.items.values_list("product_id", "quantity"))
    quantities_by_product = {}
    for product_id, quantity in items:
        quantities_by_product[product_id] = (
            quantities_by_product.get(product_id, 0) + quantity
        )

    products = Product.objects.select_for_update().filter(
        pk__in=quantities_by_product
    ).order_by("pk")
    for product in products:
        Product.objects.filter(pk=product.pk).update(
            stock=F("stock") + quantities_by_product[product.pk],
            updated_at=timezone.now(),
        )
