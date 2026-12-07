from django.core.management.base import BaseCommand

from store.models import Product


class Command(BaseCommand):
    help = "Create demonstration products without overwriting existing catalog data"

    def handle(self, *args, **options):
        products = [
            {
                "name": "Wireless Mouse",
                "description": "A comfortable wireless mouse for everyday use.",
                "price": "29.99",
                "stock": 25,
                "image": "products/wireless-mouse.jpg",
            },
            {
                "name": "Mechanical Keyboard",
                "description": "A compact mechanical keyboard with tactile keys.",
                "price": "79.99",
                "stock": 15,
                "image": "products/mechanical-keyboard.jpg",
            },
            {
                "name": "USB-C Headphones",
                "description": "Lightweight wired headphones with clear sound.",
                "price": "49.99",
                "stock": 20,
                "image": "products/usb-c-headphones.jpg",
            },
            {
                "name": "Laptop Stand",
                "description": "An adjustable aluminum stand for better posture.",
                "price": "39.99",
                "stock": 12,
                "image": "products/laptop-stand.jpg",
            },
            {
                "name": "Wireless Earbuds",
                "description": (
                    "Compact wireless earbuds with a charging case for "
                    "everyday listening."
                ),
                "price": "1499.00",
                "stock": 24,
                "image": "products/wireless-earbuds.jpg",
            },
            {
                "name": "Smart Watch",
                "description": (
                    "A versatile smartwatch for notifications, activity "
                    "tracking, and timekeeping."
                ),
                "price": "2499.00",
                "stock": 18,
                "image": "products/smart-watch.jpg",
            },
            {
                "name": "Bluetooth Speaker",
                "description": "A portable Bluetooth speaker for music at home or on the go.",
                "price": "1299.00",
                "stock": 20,
                "image": "products/bluetooth-speaker.jpg",
            },
            {
                "name": "Laptop Backpack",
                "description": (
                    "A padded laptop backpack with organized storage for "
                    "daily commutes."
                ),
                "price": "1799.00",
                "stock": 14,
                "image": "products/laptop-backpack.jpg",
            },
            {
                "name": "Power Bank",
                "description": (
                    "A portable charger for keeping phones and other USB "
                    "devices powered while traveling."
                ),
                "price": "1199.00",
                "stock": 22,
                "image": "products/power-bank.jpg",
            },
            {
                "name": "HD Webcam",
                "description": (
                    "A plug-and-play HD webcam with a built-in microphone "
                    "for calls and remote work."
                ),
                "price": "1699.00",
                "stock": 16,
                "image": "products/hd-webcam.jpg",
            },
            {
                "name": "Portable SSD",
                "description": (
                    "A compact external solid-state drive for fast file "
                    "transfers and portable backups."
                ),
                "price": "3499.00",
                "stock": 12,
                "image": "products/portable-ssd.jpg",
            },
            {
                "name": "Tablet Stand",
                "description": (
                    "An adjustable tabletop stand that holds a tablet at a "
                    "comfortable viewing angle."
                ),
                "price": "899.00",
                "stock": 18,
                "image": "products/tablet-stand.jpg",
            },
        ]

        created_count = 0
        unchanged_count = 0

        for product_data in products:
            defaults = {
                "description": product_data["description"],
                "price": product_data["price"],
                "stock": product_data["stock"],
                "image": product_data["image"],
            }

            _product, created = Product.objects.get_or_create(
                name=product_data["name"],
                defaults=defaults,
            )
            if created:
                created_count += 1
            else:
                unchanged_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Sample products ready: {created_count} created, "
                f"{unchanged_count} unchanged."
            )
        )
