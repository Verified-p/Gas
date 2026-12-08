
from django.db import models
from vendors.models import Vendor


# ======================================================
# PRODUCT CATEGORIES
# ======================================================

class ProductCategory(models.Model):

    name = models.CharField(
        max_length=100,
        unique=True
    )

    description = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        verbose_name = 'Product Category'
        verbose_name_plural = 'Product Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


# ======================================================
# PRODUCTS
# ======================================================

class Product(models.Model):

    class ProductType(models.TextChoices):
        REFILL = 'REFILL', 'Gas Refill'
        EXCHANGE = 'EXCHANGE', 'Cylinder Exchange'
        CYLINDER = 'CYLINDER', 'Complete Cylinder'
        ACCESSORY = 'ACCESSORY', 'Gas Accessory'

    # Vendor who owns the product.
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name='products'
    )

    # Category selected from the database.
    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.PROTECT,
        related_name='products'
    )

    name = models.CharField(
        max_length=200
    )

    product_type = models.CharField(
        max_length=20,
        choices=ProductType.choices
    )

    brand = models.CharField(
        max_length=100,
        blank=True
    )

    cylinder_size = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Cylinder size in kilograms, e.g. 6 or 13.'
    )

    description = models.TextField()

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    stock_quantity = models.PositiveIntegerField(
        default=0
    )

    image = models.ImageField(
        upload_to='products/',
        blank=True,
        null=True
    )

    is_available = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Product'
        verbose_name_plural = 'Products'

    def __str__(self):
        return self.name

    @property
    def in_stock(self):
        return self.stock_quantity > 0 and self.is_available
