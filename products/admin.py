
from django.contrib import admin
from .models import Product, ProductCategory


@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'created_at',
    )

    search_fields = (
        'name',
    )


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
    )

    list_filter = (
        'product_type',
        'category',
        'is_available',
    )

    search_fields = (
        'name',
        'brand',
        'vendor__business_name',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
    )
