from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .cart import CART_SESSION_KEY, get_cart_summary
from .forms import CartQuantityForm, CheckoutForm, RegistrationForm
from .models import Order, Product
from .services import (
    InsufficientStockError,
    OrderCancellationNotAllowed,
    cancel_order,
    place_order,
)

CHECKOUT_TOKEN_SESSION_KEY = "checkout_token"


def home(request):
    products = Product.objects.all()
    return render(request, "store/home.html", {"products": products})


def product_list(request):
    query = request.GET.get("q", "").strip()
    products = Product.objects.filter(stock__gt=0)
    if query:
        products = products.filter(name__icontains=query)

    paginator = Paginator(products, 8)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "store/products.html",
        {
            "page_obj": page_obj,
            "products": page_obj.object_list,
            "query": query,
        },
    )


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, "store/product_detail.html", {"product": product})


def custom_404(request, exception):
    return render(request, "store/404.html", status=404)


def cart_view(request):
    lines, total, _cart = get_cart_summary(request)
    return render(
        request,
        "store/cart.html",
        {
            "cart_lines": lines,
            "cart_total": total,
            "can_checkout": bool(lines) and all(line["stock_valid"] for line in lines),
        },
    )


@require_POST
def add_to_cart(request, product_id):
    product = Product.objects.filter(pk=product_id).first()
    if product is None:
        messages.error(request, "That product is no longer available.")
        return redirect("product_list")

    form = CartQuantityForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a valid quantity greater than zero.")
        return redirect("cart")

    _lines, _total, cart = get_cart_summary(request)
    requested_quantity = form.cleaned_data["quantity"]
    new_quantity = cart.get(str(product.pk), 0) + requested_quantity
    if product.stock < 1:
        messages.error(request, "This product is currently out of stock.")
        return redirect("cart")
    if new_quantity > product.stock:
        messages.error(
            request,
            f"Only {product.stock} of {product.name} are currently available.",
        )
        return redirect("cart")

    cart[str(product.pk)] = new_quantity
    request.session[CART_SESSION_KEY] = cart
    request.session.pop(CHECKOUT_TOKEN_SESSION_KEY, None)
    messages.success(request, f"{product.name} was added to your cart.")
    return redirect("cart")


@require_POST
def update_cart(request, product_id):
    form = CartQuantityForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a valid quantity greater than zero.")
        return redirect("cart")

    _lines, _total, cart = get_cart_summary(request)
    product = Product.objects.filter(pk=product_id).first()
    if product is None or str(product_id) not in cart:
        messages.error(request, "This product is no longer in your cart.")
        return redirect("cart")

    quantity = form.cleaned_data["quantity"]
    if product.stock < 1 or quantity > product.stock:
        messages.error(
            request,
            f"Only {product.stock} of {product.name} are currently available.",
        )
        return redirect("cart")

    cart[str(product_id)] = quantity
    request.session[CART_SESSION_KEY] = cart
    request.session.pop(CHECKOUT_TOKEN_SESSION_KEY, None)
    messages.success(request, "Your cart was updated.")
    return redirect("cart")


@require_POST
def remove_from_cart(request, product_id):
    _lines, _total, cart = get_cart_summary(request)
    if cart.pop(str(product_id), None) is not None:
        if cart:
            request.session[CART_SESSION_KEY] = cart
        else:
            request.session.pop(CART_SESSION_KEY, None)
        request.session.pop(CHECKOUT_TOKEN_SESSION_KEY, None)
        messages.success(request, "The product was removed from your cart.")
    else:
        messages.info(request, "That product was not in your cart.")
    return redirect("cart")


def _existing_order_for_token(request, token):
    try:
        checkout_token = UUID(token)
    except (AttributeError, TypeError, ValueError):
        return None
    return Order.objects.filter(
        user=request.user,
        checkout_token=checkout_token,
    ).first()


def _redirect_to_existing_order(request, token):
    order = _existing_order_for_token(request, token)
    if order is None:
        return None

    request.session.pop(CART_SESSION_KEY, None)
    request.session.pop(CHECKOUT_TOKEN_SESSION_KEY, None)
    messages.info(request, "This order has already been placed.")
    return redirect("order_confirmation", pk=order.pk)


@login_required
def checkout(request):
    lines, total, cart = get_cart_summary(request)
    if not lines:
        messages.error(request, "Your cart is empty.")
        return redirect("cart")

    if request.method == "POST":
        checkout_token = request.POST.get("checkout_token", "")
        if checkout_token != request.session.get(CHECKOUT_TOKEN_SESSION_KEY):
            duplicate_response = _redirect_to_existing_order(request, checkout_token)
            if duplicate_response is not None:
                return duplicate_response
            messages.error(request, "Your checkout session expired. Please try again.")
            return redirect("checkout")

        if any(not line["stock_valid"] for line in lines):
            messages.error(
                request,
                "Some cart quantities exceed current stock. Update your cart to continue.",
            )
            return redirect("cart")

        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = place_order(
                    user=request.user,
                    checkout_data=form.cleaned_data,
                    cart=cart,
                    checkout_token=checkout_token,
                )
            except InsufficientStockError:
                duplicate_response = _redirect_to_existing_order(
                    request,
                    checkout_token,
                )
                if duplicate_response is not None:
                    return duplicate_response
                messages.error(
                    request,
                    "Stock changed while you were checking out. Review your cart.",
                )
                return redirect("cart")
            except IntegrityError:
                duplicate_response = _redirect_to_existing_order(
                    request,
                    checkout_token,
                )
                if duplicate_response is not None:
                    return duplicate_response
                raise

            request.session.pop(CART_SESSION_KEY, None)
            request.session.pop(CHECKOUT_TOKEN_SESSION_KEY, None)
            messages.success(request, f"Order #{order.pk} was placed successfully.")
            return redirect("order_confirmation", pk=order.pk)
    else:
        form = CheckoutForm(
            initial={
                "customer_name": request.user.first_name,
                "email": request.user.email,
            }
        )
        checkout_token = uuid4().hex
        request.session[CHECKOUT_TOKEN_SESSION_KEY] = checkout_token

    return render(
        request,
        "store/checkout.html",
        {
            "cart_lines": lines,
            "cart_total": total,
            "form": form,
            "checkout_token": checkout_token,
        },
    )


@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).prefetch_related(
        "items__product"
    )
    return render(request, "store/order_history.html", {"orders": orders})


@login_required
def order_confirmation(request, pk):
    order = get_object_or_404(
        Order.objects.filter(user=request.user).prefetch_related("items__product"),
        pk=pk,
    )
    return render(request, "store/order_confirmation.html", {"order": order})


@login_required
@require_POST
def cancel_order_view(request, pk):
    order = get_object_or_404(Order.objects.filter(user=request.user), pk=pk)
    try:
        cancel_order(order=order)
    except OrderCancellationNotAllowed:
        messages.error(
            request,
            "This order can no longer be cancelled.",
        )
    else:
        messages.success(request, f"Order #{order.pk} was cancelled successfully.")
    return redirect("order_confirmation", pk=order.pk)


def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Your account has been created.")
            return redirect("home")
    else:
        form = RegistrationForm()

    return render(request, "store/register.html", {"form": form})


class StoreLoginView(LoginView):
    template_name = "store/login.html"
    redirect_authenticated_user = True


class StoreLogoutView(LogoutView):
    next_page = "home"
