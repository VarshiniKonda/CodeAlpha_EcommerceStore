from django.contrib import admin

from .models import Order, OrderItem, Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "stock", "created_at", "updated_at")
    list_filter = ("created_at", "updated_at")
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")
    list_editable = ("price", "stock")
    ordering = ("name",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "quantity", "price")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_name",
        "email",
        "status",
        "total_amount",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("customer_name", "email", "phone", "delivery_address")
    readonly_fields = (
        "user",
        "customer_name",
        "email",
        "phone",
        "delivery_address",
        "total_amount",
        "checkout_token",
        "created_at",
    )
    inlines = (OrderItemInline,)
    ordering = ("-created_at",)


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "product", "quantity", "price")
    list_filter = ("order__status",)
    search_fields = ("order__customer_name", "product__name")
    readonly_fields = ("order", "product", "quantity", "price")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
