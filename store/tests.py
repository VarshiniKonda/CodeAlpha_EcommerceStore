from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import RegistrationForm
from .models import Order, OrderItem, Product
from .services import InsufficientStockError, place_order


class ProductModelTests(TestCase):
    def test_product_string_and_ordering(self):
        product = Product.objects.create(
            name="Wireless Mouse",
            description="A comfortable wireless mouse.",
            price="29.99",
            stock=10,
        )

        self.assertEqual(str(product), "Wireless Mouse")

    def test_negative_price_is_rejected_by_validation(self):
        product = Product(
            name="Invalid Product",
            description="Invalid price",
            price="-1.00",
            stock=5,
        )

        with self.assertRaises(ValidationError):
            product.full_clean()

    def test_negative_price_is_rejected_by_database_constraint(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name="Invalid Product",
                    description="Invalid price",
                    price="-1.00",
                    stock=5,
                )


class OrderModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="test-password",
        )
        self.product = Product.objects.create(
            name="Keyboard",
            description="Mechanical keyboard",
            price="79.99",
            stock=5,
        )

    def test_order_and_order_item_strings(self):
        order = Order.objects.create(
            user=self.user,
            customer_name="CodeAlpha Student",
            email="student@example.com",
            phone="1234567890",
            delivery_address="123 Demo Street",
            total_amount="79.99",
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.product,
            quantity=1,
            price=self.product.price,
        )

        self.assertEqual(str(order), f"Order #{order.pk}")
        self.assertEqual(str(item), "Keyboard x 1")

    def test_order_item_keeps_historical_price(self):
        order = Order.objects.create(
            user=self.user,
            customer_name="CodeAlpha Student",
            email="student@example.com",
            phone="1234567890",
            delivery_address="123 Demo Street",
            total_amount="79.99",
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.product,
            quantity=1,
            price=self.product.price,
        )

        self.product.price = "89.99"
        self.product.save()
        item.refresh_from_db()

        self.assertEqual(str(item.price), "79.99")

    def test_order_item_quantity_must_be_positive(self):
        order = Order.objects.create(
            user=self.user,
            customer_name="CodeAlpha Student",
            email="student@example.com",
            phone="1234567890",
            delivery_address="123 Demo Street",
            total_amount="0.00",
        )

        item = OrderItem(
            order=order,
            product=self.product,
            quantity=0,
            price=self.product.price,
        )
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_database_rejects_nonpositive_order_item_quantity(self):
        order = Order.objects.create(
            user=self.user,
            customer_name="CodeAlpha Student",
            email="student@example.com",
            phone="1234567890",
            delivery_address="123 Demo Street",
            total_amount="0.00",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrderItem.objects.create(
                    order=order,
                    product=self.product,
                    quantity=0,
                    price=self.product.price,
                )

    def test_database_rejects_negative_order_total_and_item_price(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Order.objects.create(
                    user=self.user,
                    customer_name="CodeAlpha Student",
                    email="student@example.com",
                    phone="1234567890",
                    delivery_address="123 Demo Street",
                    total_amount="-0.01",
                )

        order = Order.objects.create(
            user=self.user,
            customer_name="CodeAlpha Student",
            email="student@example.com",
            phone="1234567890",
            delivery_address="123 Demo Street",
            total_amount="0.00",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrderItem.objects.create(
                    order=order,
                    product=self.product,
                    quantity=1,
                    price="-0.01",
                )


class HomePageTests(TestCase):
    def test_homepage_displays_products_from_database(self):
        Product.objects.create(
            name="Desk Lamp",
            description="A warm light for a home office.",
            price="34.50",
            stock=8,
        )

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Desk Lamp")
        self.assertContains(response, "34.50")
        self.assertContains(response, "View details")
        self.assertContains(response, "/static/store/css/site.css")
        self.assertContains(response, "/static/store/js/site.js")

    def test_homepage_shows_empty_product_state(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No products are available yet.")

    def test_navigation_changes_for_authenticated_users(self):
        response = self.client.get("/")
        self.assertContains(response, "Log in")
        self.assertContains(response, "Register")

        user = User.objects.create_user(username="shopper", password="test-password")
        self.client.force_login(user)
        response = self.client.get("/")

        self.assertContains(response, "Log out")
        self.assertNotContains(response, "Register")


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class CustomNotFoundTests(TestCase):
    def test_unknown_url_uses_branded_404_template_and_status(self):
        response = self.client.get("/this-page-does-not-exist/")

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "store/404.html")
        self.assertContains(response, "We couldn’t find that page.", status_code=404)


class ProductListingTests(TestCase):
    def setUp(self):
        self.available = Product.objects.create(
            name="Desk Lamp",
            description="A warm light for a home office.",
            price="34.50",
            stock=8,
        )
        self.unavailable = Product.objects.create(
            name="Travel Mug",
            description="A reusable insulated mug.",
            price="18.00",
            stock=0,
        )

    def test_listing_shows_available_products_and_searches_by_name(self):
        response = self.client.get(reverse("product_list"), {"q": "desk"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Desk Lamp")
        self.assertContains(response, "34.50")
        self.assertContains(response, reverse("product_detail", args=[self.available.pk]))
        self.assertNotContains(response, "Travel Mug")

    def test_listing_displays_uploaded_images_and_default_placeholder(self):
        self.available.image.name = "products/desk-lamp.jpg"
        self.available.save(update_fields=["image"])
        self.unavailable.stock = 1
        self.unavailable.save(update_fields=["stock"])

        response = self.client.get(reverse("product_list"))

        self.assertContains(response, 'src="/media/products/desk-lamp.jpg"')
        self.assertContains(
            response,
            'src="/static/store/images/product-placeholder.svg"',
        )
        self.assertContains(response, 'alt="No image available for Travel Mug"')

    def test_listing_excludes_out_of_stock_products_and_has_empty_state(self):
        self.available.stock = 0
        self.available.save(update_fields=["stock"])

        response = self.client.get(reverse("product_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No products are currently available.")
        self.assertNotContains(response, "Desk Lamp")
        self.assertNotContains(response, "Travel Mug")

    def test_search_shows_empty_state_when_no_products_match(self):
        response = self.client.get(reverse("product_list"), {"q": "not-a-product"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No products match your search.")
        self.assertContains(response, "browse all products")

    def test_listing_paginates_and_preserves_search_query(self):
        for number in range(9):
            Product.objects.create(
                name=f"Desk accessory {number}",
                description="An everyday desk accessory.",
                price="10.00",
                stock=1,
            )

        response = self.client.get(
            reverse("product_list"),
            {"q": "desk", "page": "2"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].number, 2)
        self.assertContains(response, "q=desk&amp;page=1")


class ProductDetailTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Desk Lamp",
            description="A warm adjustable light.\nMade for your home office.",
            price="34.50",
            stock=8,
        )

    def test_detail_shows_description_price_stock_and_navigation(self):
        response = self.client.get(
            reverse("product_detail", args=[self.product.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Desk Lamp")
        self.assertContains(response, "A warm adjustable light.")
        self.assertContains(response, "34.50")
        self.assertContains(response, "8 available in stock")
        self.assertContains(response, reverse("product_list"))
        self.assertContains(
            response,
            'src="/static/store/images/product-placeholder.svg"',
        )

    def test_detail_displays_uploaded_product_image(self):
        self.product.image.name = "products/desk-lamp.jpg"
        self.product.save(update_fields=["image"])

        response = self.client.get(
            reverse("product_detail", args=[self.product.pk])
        )

        self.assertContains(response, 'src="/media/products/desk-lamp.jpg"')

    def test_detail_returns_404_for_unknown_product(self):
        response = self.client.get(reverse("product_detail", args=[99999]))

        self.assertEqual(response.status_code, 404)


class AuthenticationTests(TestCase):
    valid_registration = {
        "full_name": "Taylor Student",
        "username": "taylor_student",
        "email": "taylor@example.com",
        "password1": "VioletRiver!7429",
        "password2": "VioletRiver!7429",
    }

    def test_registration_creates_user_and_logs_them_in(self):
        response = self.client.post(reverse("register"), self.valid_registration)

        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="taylor_student")
        self.assertEqual(user.first_name, "Taylor Student")
        self.assertEqual(user.email, "taylor@example.com")
        self.assertTrue(user.check_password("VioletRiver!7429"))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        User.objects.create_user(
            username="existing",
            email="taylor@example.com",
            password="AnotherSecure!7429",
        )
        registration = {
            **self.valid_registration,
            "email": "TAYLOR@example.com",
        }

        response = self.client.post(reverse("register"), registration)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account with this email already exists.")
        self.assertEqual(User.objects.count(), 1)

    def test_registration_rejects_duplicate_username(self):
        User.objects.create_user(
            username="taylor_student",
            email="existing@example.com",
            password="AnotherSecure!7429",
        )

        response = self.client.post(reverse("register"), self.valid_registration)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This username is already in use.")
        self.assertEqual(User.objects.count(), 1)

    def test_registration_requires_matching_passwords(self):
        registration = {
            **self.valid_registration,
            "password2": "DifferentRiver!7429",
        }

        response = self.client.post(reverse("register"), registration)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The two password fields didn’t match.")
        self.assertEqual(User.objects.count(), 0)

    def test_login_and_post_logout(self):
        user = User.objects.create_user(
            username="taylor_student",
            email="taylor@example.com",
            password="VioletRiver!7429",
        )

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "VioletRiver!7429"},
        )
        self.assertRedirects(response, reverse("home"))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse("login"),
            {"username": "unknown", "password": "incorrect"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password")

    def test_login_rejects_external_next_redirect(self):
        User.objects.create_user(
            username="taylor_student",
            email="taylor@example.com",
            password="VioletRiver!7429",
        )

        response = self.client.post(
            f"{reverse('login')}?next=https://example.com",
            {
                "username": "taylor_student",
                "password": "VioletRiver!7429",
                "next": "https://example.com",
            },
        )

        self.assertRedirects(response, reverse("home"))


class CartTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Desk Lamp",
            description="A warm adjustable light.",
            price="34.50",
            stock=5,
        )
        self.add_url = reverse("add_to_cart", args=[self.product.pk])

    def test_cart_is_empty_initially(self):
        response = self.client.get(reverse("cart"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your cart is empty.")

    def test_add_and_repeated_add_merge_product_quantities(self):
        self.client.post(self.add_url, {"quantity": "1"})
        response = self.client.post(self.add_url, {"quantity": "2"})

        self.assertRedirects(response, reverse("cart"))
        self.assertEqual(self.client.session["cart"], {str(self.product.pk): 3})

        response = self.client.get(reverse("cart"))
        self.assertEqual(len(response.context["cart_lines"]), 1)
        self.assertEqual(response.context["cart_lines"][0]["subtotal"], Decimal("103.50"))
        self.assertEqual(response.context["cart_total"], Decimal("103.50"))

    def test_add_rejects_invalid_and_over_stock_quantities(self):
        for quantity in ("0", "not-a-number", "6"):
            self.client.post(self.add_url, {"quantity": quantity})
            self.assertNotIn("cart", self.client.session)

    def test_update_rejects_invalid_or_over_stock_quantities(self):
        self.client.post(self.add_url, {"quantity": "2"})

        for quantity in ("0", "6"):
            self.client.post(
                reverse("update_cart", args=[self.product.pk]),
                {"quantity": quantity},
            )
            self.assertEqual(
                self.client.session["cart"],
                {str(self.product.pk): 2},
            )

    def test_cart_totals_use_current_database_price(self):
        self.client.post(self.add_url, {"quantity": "2"})
        self.product.price = "50.00"
        self.product.save(update_fields=["price"])

        response = self.client.get(reverse("cart"))

        self.assertEqual(response.context["cart_total"], Decimal("100.00"))

    def test_cart_displays_uploaded_and_default_product_images(self):
        self.client.post(self.add_url, {"quantity": "1"})
        response = self.client.get(reverse("cart"))
        self.assertContains(
            response,
            'src="/static/store/images/product-placeholder.svg"',
        )

        self.product.image.name = "products/desk-lamp.jpg"
        self.product.save(update_fields=["image"])
        response = self.client.get(reverse("cart"))

        self.assertContains(response, 'src="/media/products/desk-lamp.jpg"')

    def test_add_rejects_unavailable_or_missing_products(self):
        self.product.stock = 0
        self.product.save(update_fields=["stock"])

        self.client.post(self.add_url, {"quantity": "1"})
        self.client.post(
            reverse("add_to_cart", args=[self.product.pk + 100]),
            {"quantity": "1"},
        )

        self.assertNotIn("cart", self.client.session)

    def test_cart_mutations_require_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        forbidden = csrf_client.post(self.add_url, {"quantity": "1"})
        self.assertEqual(forbidden.status_code, 403)

        page = csrf_client.get(reverse("product_list"))
        csrf_token = page.cookies["csrftoken"].value
        response = csrf_client.post(
            self.add_url,
            {"quantity": "1", "csrfmiddlewaretoken": csrf_token},
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertRedirects(response, reverse("cart"))
        self.assertEqual(
            csrf_client.session["cart"],
            {str(self.product.pk): 1},
        )

    def test_update_and_remove_require_post_and_change_the_cart(self):
        self.client.post(self.add_url, {"quantity": "2"})

        get_response = self.client.get(
            reverse("update_cart", args=[self.product.pk]),
            {"quantity": "3"},
        )
        self.assertEqual(get_response.status_code, 405)

        update_response = self.client.post(
            reverse("update_cart", args=[self.product.pk]),
            {"quantity": "4"},
        )
        self.assertRedirects(update_response, reverse("cart"))
        self.assertEqual(self.client.session["cart"], {str(self.product.pk): 4})

        remove_response = self.client.post(
            reverse("remove_from_cart", args=[self.product.pk])
        )
        self.assertRedirects(remove_response, reverse("cart"))
        self.assertNotIn("cart", self.client.session)

    def test_stale_quantity_is_flagged_and_checkout_is_disabled(self):
        session = self.client.session
        session["cart"] = {str(self.product.pk): 6}
        session.save()

        response = self.client.get(reverse("cart"))

        self.assertFalse(response.context["can_checkout"])
        self.assertContains(response, "Only 5 currently available.")


class CheckoutTests(TestCase):
    checkout_data = {
        "customer_name": "Taylor Student",
        "email": "taylor@example.com",
        "phone": "555-0100",
        "delivery_address": "10 Example Street\nExample City",
    }

    def setUp(self):
        self.user = User.objects.create_user(
            username="checkout_user",
            email="account@example.com",
            password="SecurePass!7429",
            first_name="Taylor Student",
        )
        self.product = Product.objects.create(
            name="Desk Lamp",
            description="A warm adjustable light.",
            price="34.50",
            stock=10,
        )
        self.client.force_login(self.user)
        self.set_cart(2)

    def set_cart(self, quantity):
        session = self.client.session
        session["cart"] = {str(self.product.pk): quantity}
        session.save()

    def checkout_token(self):
        response = self.client.get(reverse("checkout"))
        self.assertEqual(response.status_code, 200)
        return response.context["checkout_token"]

    def post_order(self, token, **extra_data):
        return self.client.post(
            reverse("checkout"),
            {
                **self.checkout_data,
                "checkout_token": token,
                **extra_data,
            },
        )

    def test_checkout_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse("checkout"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('checkout')}",
        )

    def test_checkout_shows_form_and_server_calculated_summary(self):
        response = self.client.get(reverse("checkout"))

        self.assertContains(response, "Delivery information")
        self.assertContains(response, "Desk Lamp")
        self.assertContains(response, "69.00")
        self.assertContains(response, "No payment details are collected.")

    def test_empty_cart_cannot_be_checked_out(self):
        session = self.client.session
        session.pop("cart", None)
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertRedirects(response, reverse("cart"))
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_creates_order_reduces_stock_and_clears_cart(self):
        token = self.checkout_token()

        response = self.post_order(token, total_amount="0.01")

        order = Order.objects.get()
        item = OrderItem.objects.get(order=order)
        self.assertRedirects(
            response,
            reverse("order_confirmation", args=[order.pk]),
        )
        self.assertEqual(order.user, self.user)
        self.assertEqual(order.total_amount, Decimal("69.00"))
        self.assertEqual(item.product, self.product)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.price, Decimal("34.50"))
        self.assertEqual(
            sum(
                (order_item.price * order_item.quantity for order_item in order.items.all()),
                Decimal("0.00"),
            ),
            order.total_amount,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)
        self.assertNotIn("cart", self.client.session)

    def test_order_total_sums_all_order_items(self):
        second_product = Product.objects.create(
            name="Travel Mug",
            description="A reusable insulated mug.",
            price="8.00",
            stock=5,
        )
        session = self.client.session
        session["cart"] = {
            str(self.product.pk): 2,
            str(second_product.pk): 3,
        }
        session.save()
        token = self.checkout_token()

        self.post_order(token)

        order = Order.objects.get()
        self.assertEqual(order.total_amount, Decimal("93.00"))
        self.assertEqual(
            sum(
                (item.price * item.quantity for item in order.items.all()),
                Decimal("0.00"),
            ),
            order.total_amount,
        )

    def test_duplicate_checkout_token_does_not_create_or_charge_a_second_order(self):
        token = self.checkout_token()
        first_response = self.post_order(token)
        order = Order.objects.get()
        self.assertRedirects(
            first_response,
            reverse("order_confirmation", args=[order.pk]),
        )

        session = self.client.session
        session["cart"] = {str(self.product.pk): 2}
        session["checkout_token"] = token
        session.save()
        duplicate_response = self.post_order(token)

        self.assertRedirects(
            duplicate_response,
            reverse("order_confirmation", args=[order.pk]),
        )
        self.assertEqual(Order.objects.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)

    def test_checkout_rejects_stock_that_changed_after_cart_addition(self):
        token = self.checkout_token()
        self.product.stock = 1
        self.product.save(update_fields=["stock"])

        response = self.post_order(token)

        self.assertRedirects(response, reverse("cart"))
        self.assertEqual(Order.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)

    def test_stock_failure_rolls_back_earlier_decrements_and_order_creation(self):
        unavailable = Product.objects.create(
            name="Unavailable Cable",
            description="A cable that is out of stock.",
            price="8.00",
            stock=0,
        )

        with self.assertRaises(InsufficientStockError):
            place_order(
                user=self.user,
                checkout_data=self.checkout_data,
                cart={
                    str(self.product.pk): 1,
                    str(unavailable.pk): 1,
                },
                checkout_token=uuid4().hex,
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 10)
        self.assertEqual(Order.objects.count(), 0)

    def test_invalid_checkout_form_does_not_create_an_order(self):
        token = self.checkout_token()

        response = self.post_order(token, email="not-an-email")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a valid email address.")
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_rejects_invalid_phone_number(self):
        token = self.checkout_token()

        response = self.post_order(token, phone="call me")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a valid phone number.")
        self.assertEqual(Order.objects.count(), 0)


class OrderHistoryTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner",
            password="OwnerPass!7429",
        )
        self.other_user = User.objects.create_user(
            username="other",
            password="OtherPass!7429",
        )
        self.product = Product.objects.create(
            name="Travel Mug",
            description="A reusable insulated mug.",
            price="18.00",
            stock=4,
        )
        self.owner_order = self.create_order(self.owner, "Owner order")
        self.other_order = self.create_order(self.other_user, "Private other order")

    def create_order(self, user, customer_name):
        return Order.objects.create(
            user=user,
            customer_name=customer_name,
            email=f"{user.username}@example.com",
            phone="555-0100",
            delivery_address="10 Example Street",
            total_amount="18.00",
        )

    def test_history_only_shows_the_logged_in_users_orders(self):
        OrderItem.objects.create(
            order=self.owner_order,
            product=self.product,
            quantity=1,
            price=self.product.price,
        )
        self.client.force_login(self.owner)

        response = self.client.get(reverse("order_history"))

        self.assertContains(response, f"Order #{self.owner_order.pk}")
        self.assertNotContains(response, f"Order #{self.other_order.pk}")
        self.assertContains(response, ">Cancel Order</button>")
        self.assertContains(response, "Travel Mug × 1")
        self.assertContains(response, 'class="order-item-image"')
        self.assertContains(response, 'width="100" height="100"')
        self.assertContains(
            response,
            'src="/static/store/images/product-placeholder.svg"',
        )

    def test_cancelled_order_remains_visible_without_cancel_button(self):
        self.owner_order.status = Order.Status.CANCELLED
        self.owner_order.save(update_fields=["status"])
        OrderItem.objects.create(
            order=self.owner_order,
            product=self.product,
            quantity=1,
            price=self.product.price,
        )
        self.client.force_login(self.owner)

        response = self.client.get(reverse("order_history"))

        self.assertContains(response, f"Order #{self.owner_order.pk}")
        self.assertContains(response, '<span class="order-status">Cancelled</span>')
        self.assertContains(response, "Travel Mug × 1")
        self.assertNotContains(response, ">Cancel Order</button>")

    def test_order_detail_is_private_to_the_order_owner(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("order_confirmation", args=[self.owner_order.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_owner_can_view_order_confirmation_details(self):
        self.product.image.name = "products/travel-mug.jpg"
        self.product.save(update_fields=["image"])
        OrderItem.objects.create(
            order=self.owner_order,
            product=self.product,
            quantity=1,
            price=self.product.price,
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("order_confirmation", args=[self.owner_order.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"Order #{self.owner_order.pk}")
        self.assertContains(response, "Travel Mug × 1")
        self.assertContains(response, "18.00")
        self.assertContains(response, 'src="/media/products/travel-mug.jpg"')
        self.assertContains(response, 'width="100" height="100"')
        self.assertContains(response, ">Cancel Order</button>")

    def test_owner_can_cancel_order_and_stock_is_restored_once(self):
        OrderItem.objects.create(
            order=self.owner_order,
            product=self.product,
            quantity=2,
            price=self.product.price,
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("cancel_order", args=[self.owner_order.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Order.objects.get(pk=self.owner_order.pk).status,
            Order.Status.CANCELLED,
        )
        self.assertEqual(Product.objects.get(pk=self.product.pk).stock, 6)
        self.assertContains(response, "was cancelled successfully")
        self.assertNotContains(response, ">Cancel Order</button>")

        response = self.client.post(
            reverse("cancel_order", args=[self.owner_order.pk]),
            follow=True,
        )

        self.assertEqual(Product.objects.get(pk=self.product.pk).stock, 6)
        self.assertContains(response, "can no longer be cancelled")

    def test_customer_cannot_cancel_another_customers_order(self):
        OrderItem.objects.create(
            order=self.owner_order,
            product=self.product,
            quantity=2,
            price=self.product.price,
        )
        self.client.force_login(self.other_user)

        response = self.client.post(
            reverse("cancel_order", args=[self.owner_order.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            Order.objects.get(pk=self.owner_order.pk).status,
            Order.Status.PENDING,
        )
        self.assertEqual(Product.objects.get(pk=self.product.pk).stock, 4)

    def test_cancel_order_rejects_get_requests(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("cancel_order", args=[self.owner_order.pk])
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(
            Order.objects.get(pk=self.owner_order.pk).status,
            Order.Status.PENDING,
        )

    def test_shipped_and_delivered_orders_cannot_be_cancelled(self):
        self.client.force_login(self.owner)
        for status in (Order.Status.SHIPPED, Order.Status.DELIVERED):
            with self.subTest(status=status):
                order = self.create_order(self.owner, f"{status} order")
                order.status = status
                order.save(update_fields=["status"])
                OrderItem.objects.create(
                    order=order,
                    product=self.product,
                    quantity=2,
                    price=self.product.price,
                )

                response = self.client.post(
                    reverse("cancel_order", args=[order.pk]),
                    follow=True,
                )

                self.assertEqual(
                    Order.objects.get(pk=order.pk).status,
                    status,
                )
                self.assertEqual(Product.objects.get(pk=self.product.pk).stock, 4)
                self.assertContains(response, "can no longer be cancelled")
                self.assertNotContains(response, ">Cancel Order</button>")

    def test_anonymous_users_are_redirected_from_order_history(self):
        response = self.client.get(reverse("order_history"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('order_history')}",
        )


class CsrfCoverageTests(TestCase):
    def test_authentication_and_checkout_posts_require_csrf(self):
        client = Client(enforce_csrf_checks=True)

        self.assertEqual(client.post(reverse("register"), {}).status_code, 403)
        self.assertEqual(client.post(reverse("login"), {}).status_code, 403)

        user = User.objects.create_user(
            username="csrf_user",
            password="SecurePass!7429",
        )
        client.force_login(user)

        self.assertEqual(client.post(reverse("logout"), {}).status_code, 403)
        self.assertEqual(client.post(reverse("checkout"), {}).status_code, 403)
        order = Order.objects.create(
            user=user,
            customer_name="CSRF User",
            email="csrf@example.com",
            phone="555-0100",
            delivery_address="10 Example Street",
            total_amount="0.00",
        )
        self.assertEqual(
            client.post(reverse("cancel_order", args=[order.pk]), {}).status_code,
            403,
        )


class SampleProductCommandTests(TestCase):
    def test_clean_seed_includes_all_catalog_images(self):
        call_command("load_sample_products", stdout=StringIO())

        self.assertEqual(Product.objects.count(), 12)
        for product in Product.objects.all():
            with self.subTest(product=product.name):
                self.assertTrue(product.image.name)
                self.assertTrue(Path(product.image.path).is_file())

    def test_repeated_run_preserves_existing_product_data_without_duplicates(self):
        existing = Product.objects.create(
            name="Wireless Mouse",
            description="A manually edited product.",
            price="44.00",
            stock=7,
        )

        first_output = StringIO()
        call_command("load_sample_products", stdout=first_output)
        second_output = StringIO()
        call_command("load_sample_products", stdout=second_output)

        self.assertIn("11 created, 1 unchanged.", first_output.getvalue())
        self.assertIn("0 created, 12 unchanged.", second_output.getvalue())
        self.assertEqual(Product.objects.count(), 12)
        existing.refresh_from_db()
        self.assertEqual(existing.description, "A manually edited product.")
        self.assertEqual(existing.price, Decimal("44.00"))
        self.assertEqual(existing.stock, 7)
        self.assertEqual(existing.image.name, "")

        for name, image in (
            ("Mechanical Keyboard", "products/mechanical-keyboard.jpg"),
            ("USB-C Headphones", "products/usb-c-headphones.jpg"),
            ("Laptop Stand", "products/laptop-stand.jpg"),
        ):
            with self.subTest(product=name):
                self.assertEqual(Product.objects.get(name=name).image.name, image)

        expected_products = {
            "Wireless Earbuds": ("1499.00", 24, "products/wireless-earbuds.jpg"),
            "Smart Watch": ("2499.00", 18, "products/smart-watch.jpg"),
            "Bluetooth Speaker": (
                "1299.00",
                20,
                "products/bluetooth-speaker.jpg",
            ),
            "Laptop Backpack": ("1799.00", 14, "products/laptop-backpack.jpg"),
            "Power Bank": ("1199.00", 22, "products/power-bank.jpg"),
            "HD Webcam": ("1699.00", 16, "products/hd-webcam.jpg"),
            "Portable SSD": ("3499.00", 12, "products/portable-ssd.jpg"),
            "Tablet Stand": ("899.00", 18, "products/tablet-stand.jpg"),
        }
        for name, (price, stock, image) in expected_products.items():
            with self.subTest(product=name):
                product = Product.objects.get(name=name)
                self.assertEqual(product.price, Decimal(price))
                self.assertEqual(product.stock, stock)
                self.assertTrue(product.description)
                self.assertEqual(product.image.name, image)

    def test_new_products_are_listed_searchable_and_checkout_eligible(self):
        existing_products = [
            ("Wireless Mouse", "products/wireless-mouse.jpg"),
            ("Mechanical Keyboard", "products/mechanical-keyboard.jpg"),
            ("USB-C Headphones", "products/usb-c-headphones.jpg"),
            ("Laptop Stand", "products/laptop-stand.jpg"),
        ]
        for name, image in existing_products:
            Product.objects.create(
                name=name,
                description=f"Existing product: {name}.",
                price="25.00",
                stock=5,
                image=image,
            )
        call_command("load_sample_products", stdout=StringIO())
        products = list(Product.objects.order_by("name"))
        home_response = self.client.get(reverse("home"))
        self.assertEqual(home_response.status_code, 200)
        for product in products:
            self.assertContains(home_response, product.name)
            self.assertContains(home_response, product.image.url)

        listing_pages = []
        for page_number in (1, 2):
            response = self.client.get(
                reverse("product_list"),
                {"page": page_number},
            )
            self.assertEqual(response.status_code, 200)
            listing_pages.append(response)
            for product in response.context["page_obj"].object_list:
                self.assertContains(response, product.name)
                self.assertContains(response, product.image.url)
        self.assertEqual(listing_pages[0].context["page_obj"].paginator.count, 12)

        for product in products:
            with self.subTest(image=product.image.name):
                self.assertTrue(Path(product.image.path).is_file())

        search_response = self.client.get(
            reverse("product_list"),
            {"q": "Power Bank"},
        )
        self.assertContains(search_response, "Power Bank")
        self.assertNotContains(search_response, "HD Webcam")

        new_products = Product.objects.filter(
            name__in=[
                "Wireless Earbuds",
                "Smart Watch",
                "Bluetooth Speaker",
                "Laptop Backpack",
                "Power Bank",
                "HD Webcam",
                "Portable SSD",
                "Tablet Stand",
            ]
        )
        self.assertEqual(new_products.count(), 8)
        for product in new_products:
            with self.subTest(product=product.name):
                detail_response = self.client.get(
                    reverse("product_detail", args=[product.pk])
                )
                self.assertContains(detail_response, product.name)
                self.assertContains(detail_response, product.image.url)

        user = User.objects.create_user(
            username="catalog_checkout",
            password="SecurePass!7429",
        )
        self.client.force_login(user)
        for product in new_products:
            self.client.post(
                reverse("add_to_cart", args=[product.pk]),
                {"quantity": "1"},
            )

        cart_response = self.client.get(reverse("cart"))
        for product in new_products:
            self.assertContains(cart_response, product.name)
            self.assertContains(cart_response, product.image.url)

        checkout_response = self.client.get(reverse("checkout"))
        self.assertEqual(checkout_response.status_code, 200)
        order_response = self.client.post(
            reverse("checkout"),
            {
                "customer_name": "Catalog Buyer",
                "email": "buyer@example.com",
                "phone": "555-0100",
                "delivery_address": "10 Example Street",
                "checkout_token": checkout_response.context["checkout_token"],
            },
        )
        self.assertEqual(order_response.status_code, 302)
        order = Order.objects.get(user=user)
        self.assertEqual(order.items.count(), new_products.count())

        for url in (
            reverse("order_history"),
            reverse("order_confirmation", args=[order.pk]),
        ):
            response = self.client.get(url)
            for product in new_products:
                self.assertContains(response, product.image.url)


class AdminManagementTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="store_admin",
            email="admin@example.com",
            password="AdminPass!7429",
        )
        self.product = Product.objects.create(
            name="Desk Lamp",
            description="A warm adjustable light.",
            price="34.50",
            stock=5,
        )
        self.order = Order.objects.create(
            user=self.admin_user,
            customer_name="Store Admin",
            email="admin@example.com",
            phone="555-0100",
            delivery_address="10 Example Street",
            total_amount="69.00",
        )
        self.item = OrderItem.objects.create(
            order=self.order,
            product=self.product,
            quantity=2,
            price=self.product.price,
        )
        self.client.force_login(self.admin_user)

    def test_admin_lists_products_and_orders_and_keeps_order_snapshots_read_only(self):
        product_list = self.client.get(reverse("admin:store_product_changelist"))
        product_change = self.client.get(
            reverse("admin:store_product_change", args=[self.product.pk])
        )
        order_list = self.client.get(reverse("admin:store_order_changelist"))
        order_change = self.client.get(
            reverse("admin:store_order_change", args=[self.order.pk])
        )

        self.assertEqual(product_list.status_code, 200)
        self.assertContains(product_list, "Desk Lamp")
        self.assertEqual(product_change.status_code, 200)
        self.assertIn("image", product_change.context["adminform"].form.fields)
        self.assertEqual(order_list.status_code, 200)
        self.assertContains(order_list, "Store Admin")
        self.assertEqual(order_change.status_code, 200)

        order_form = order_change.context["adminform"].form
        self.assertIn("status", order_form.fields)
        self.assertNotIn("user", order_form.fields)
        self.assertNotIn("customer_name", order_form.fields)
        self.assertNotIn("total_amount", order_form.fields)
        inline = order_change.context["inline_admin_formsets"][0]
        self.assertFalse(inline.has_add_permission)
        self.assertFalse(inline.has_delete_permission)
        self.assertNotIn("quantity", inline.formset.forms[0].fields)
        self.assertNotIn("product", inline.formset.forms[0].fields)
        self.assertNotIn("price", inline.formset.forms[0].fields)

    def test_product_admin_accepts_image_upload(self):
        image_buffer = BytesIO()
        Image.new("RGB", (1, 1), color=(40, 80, 60)).save(
            image_buffer,
            format="PNG",
        )
        upload = SimpleUploadedFile(
            "desk-lamp.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("admin:store_product_change", args=[self.product.pk]),
                    {
                        "name": self.product.name,
                        "description": self.product.description,
                        "price": str(self.product.price),
                        "image": upload,
                        "stock": str(self.product.stock),
                        "_save": "Save",
                    },
                )

                self.assertEqual(response.status_code, 302)
                self.product.refresh_from_db()
                self.assertEqual(self.product.image.name, "products/desk-lamp.png")
                self.assertTrue(
                    Path(media_root, "products", "desk-lamp.png").is_file()
                )

    def test_order_item_admin_is_view_only(self):
        item_change = self.client.get(
            reverse("admin:store_orderitem_change", args=[self.item.pk])
        )

        self.assertEqual(item_change.status_code, 200)
        self.assertNotIn("quantity", item_change.context["adminform"].form.fields)
        self.assertEqual(
            self.client.get(reverse("admin:store_orderitem_add")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("admin:store_orderitem_delete", args=[self.item.pk])
            ).status_code,
            403,
        )
