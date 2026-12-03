
from django.contrib import admin
from .models import Order, OrderItem

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = (
        'product_name',
        'unit_price',
        'quantity',
        'line_total',
    )
    can_delete = False

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'customer',
        'vendor',
        'total_amount',
        'status',
        'payment_status',
        'created_at',
    )

    list_filter = (
        'status',
        'payment_status',
        'created_at',
        'vendor',
    )

    search_fields = (
        'order_number',
        'customer__username',
        'customer__email',
        'vendor__business_name',
        'delivery_phone',
    )

    readonly_fields = (
        'order_number',
        'customer',
        'vendor',
        'subtotal',
        'delivery_fee',
        'total_amount',
        'created_at',
        'updated_at',
    )

    inlines = [OrderItemInline]

    list_per_page = 25

@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = (
        'product_name',
        'order',
        'unit_price',
        'quantity',
        'line_total',
    )

    search_fields = (
        'product_name',
        'order__order_number',
    )

    readonly_fields = (
        'order',
        'product',
        'product_name',
        'unit_price',
        'quantity',
        'line_total',
    )