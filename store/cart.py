from decimal import Decimal

from django.contrib import messages

from .models import Product

CART_SESSION_KEY = "cart"


def cart_item_count(request):
    cart = request.session.get(CART_SESSION_KEY, {})
    if not isinstance(cart, dict):
        return {"cart_item_count": 0}

    return {
        "cart_item_count": sum(
            quantity
            for quantity in cart.values()
            if isinstance(quantity, int) and not isinstance(quantity, bool) and quantity > 0
        )
    }


def get_cart_summary(request):
    raw_cart = request.session.get(CART_SESSION_KEY, {})
    invalid_entries = not isinstance(raw_cart, dict)
    if invalid_entries:
        raw_cart = {}

    cart = {}
    for raw_product_id, raw_quantity in raw_cart.items():
        if isinstance(raw_quantity, bool):
            invalid_entries = True
            continue
        if not isinstance(raw_quantity, (int, str)):
            invalid_entries = True
            continue
        if isinstance(raw_quantity, str) and not raw_quantity.strip().isdecimal():
            invalid_entries = True
            continue
        try:
            product_id = int(raw_product_id)
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            invalid_entries = True
            continue
        if product_id < 1 or quantity < 1:
            invalid_entries = True
            continue
        key = str(product_id)
        cart[key] = cart.get(key, 0) + quantity

    product_ids = [int(product_id) for product_id in cart]
    products = {
        product.pk: product
        for product in Product.objects.filter(pk__in=product_ids)
    }
    missing_ids = [product_id for product_id in product_ids if product_id not in products]
    for product_id in missing_ids:
        cart.pop(str(product_id), None)

    if missing_ids:
        messages.warning(
            request,
            "A product that was removed from the store has been removed from your cart.",
        )
    if invalid_entries:
        messages.warning(
            request,
            "Some invalid cart entries were removed. Please review your cart.",
        )

    if cart != request.session.get(CART_SESSION_KEY, {}):
        if cart:
            request.session[CART_SESSION_KEY] = cart
        else:
            request.session.pop(CART_SESSION_KEY, None)

    lines = []
    total = Decimal("0.00")
    for product_id, quantity in cart.items():
        product = products[int(product_id)]
        subtotal = product.price * quantity
        lines.append(
            {
                "product": product,
                "quantity": quantity,
                "subtotal": subtotal,
                "stock_valid": product.stock > 0 and quantity <= product.stock,
            }
        )
        total += subtotal

    return lines, total, cart
