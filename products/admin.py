
from django.contrib import admin, messages

from .models import Product, ProductCategory


# ======================================================
# PRODUCT CATEGORY ADMINISTRATION
# ======================================================

@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'created_at',
    )

    search_fields = (
        'name',
        'description',
    )

    ordering = (
        'name',
    )

    readonly_fields = (
        'created_at',
    )

    list_per_page = 25


# ======================================================
# PRODUCT ADMINISTRATION
# ======================================================

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'vendor',
        'category',
        'product_type',
        'price',
        'stock_quantity',
        'is_available',
        'created_at',
    )

    list_filter = (
        'product_type',
        'category',
        'is_available',
        'vendor',
        'created_at',
    )

    search_fields = (
        'name',
        'brand',
        'description',
        'vendor__business_name',
        'category__name',
    )

    ordering = (
        '-created_at',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
    )

    list_editable = (
        'price',
        'stock_quantity',
        'is_available',
    )

    list_per_page = 30

    autocomplete_fields = (
        'vendor',
        'category',
    )

    # --------------------------------------------------
    # ORGANIZE PRODUCT DETAILS
    # --------------------------------------------------

    fieldsets = (
        (
            'Product Information',
            {
                'fields': (
                    'name',
                    'category',
                    'product_type',
                    'brand',
                    'cylinder_size',
                    'description',
                )
            },
        ),

        (
            'Pricing and Stock',
            {
                'fields': (
                    'price',
                    'stock_quantity',
                    'is_available',
                )
            },
        ),

        (
            'Product Image',
            {
                'fields': (
                    'image',
                )
            },
        ),

        (
            'System Information',
            {
                'fields': (
                    'created_at',
                    'updated_at',
                ),
                'classes': ('collapse',),
            },
        ),
    )

    # --------------------------------------------------
    # ADMIN ACTIONS
    # --------------------------------------------------

    actions = (
        'publish_products',
        'unpublish_products',
        'mark_out_of_stock',
    )

    @admin.action(description='Make selected products available')
    def publish_products(self, request, queryset):

        updated = queryset.filter(
            stock_quantity__gt=0
        ).update(is_available=True)

        self.message_user(
            request,
            f'{updated} product(s) made available.',
            messages.SUCCESS,
        )

    @admin.action(description='Make selected products unavailable')
    def unpublish_products(self, request, queryset):

        updated = queryset.update(
            is_available=False
        )

        self.message_user(
            request,
            f'{updated} product(s) made unavailable.',
            messages.SUCCESS,
        )

    @admin.action(description='Mark selected products out of stock')
    def mark_out_of_stock(self, request, queryset):

        updated = queryset.update(
            stock_quantity=0,
            is_available=False,
        )

        self.message_user(
            request,
            f'{updated} product(s) marked out of stock.',
            messages.SUCCESS,
        )
