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
            },
            {
                "name": "Mechanical Keyboard",
                "description": "A compact mechanical keyboard with tactile keys.",
                "price": "79.99",
                "stock": 15,
            },
            {
                "name": "USB-C Headphones",
                "description": "Lightweight wired headphones with clear sound.",
                "price": "49.99",
                "stock": 20,
            },
            {
                "name": "Laptop Stand",
                "description": "An adjustable aluminum stand for better posture.",
                "price": "39.99",
                "stock": 12,
            },
        ]

        created_count = 0
        unchanged_count = 0

        for product_data in products:
            _product, created = Product.objects.get_or_create(
                name=product_data["name"],
                defaults={
                    "description": product_data["description"],
                    "price": product_data["price"],
                    "stock": product_data["stock"],
                },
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
