
import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone


class Payment(models.Model):

    class Method(models.TextChoices):
        MPESA = 'MPESA', 'M-Pesa'
        COD = 'COD', 'Cash on Delivery'

    class Status(models.TextChoices):
        INITIATED = 'INITIATED', 'Initiated'
        PENDING = 'PENDING', 'Pending Confirmation'
        SUCCESS = 'SUCCESS', 'Successful'
        FAILED = 'FAILED', 'Failed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        REVERSED = 'REVERSED', 'Reversed'

    # Unique GASLINK payment reference
    payment_reference = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    # Related order
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.PROTECT,
        related_name='payments'
    )

    # Payment method
    method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.MPESA
    )

    # Transaction amount
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    currency = models.CharField(
        max_length=3,
        default='KES'
    )

    # Customer payment phone number
    phone_number = models.CharField(
        max_length=20,
        blank=True
    )

    # Safaricom transaction identifiers
    merchant_request_id = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        db_index=True
    )

    checkout_request_id = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        unique=True
    )

    mpesa_receipt_number = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        unique=True
    )

    # Payment status
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.INITIATED,
        db_index=True
    )

    # Daraja response details
    result_code = models.CharField(
        max_length=20,
        blank=True
    )

    result_description = models.TextField(
        blank=True
    )

    # Safaricom callback data
    callback_data = models.JSONField(
        default=dict,
        blank=True
    )

    # Transaction timestamps
    paid_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ['-created_at']

        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='payment_amount_must_be_positive'
            )
        ]

        indexes = [
            models.Index(
                fields=['order', 'status'],
                name='payment_order_status_idx'
            ),
            models.Index(
                fields=['status', 'created_at'],
                name='payment_status_date_idx'
            ),
        ]

    def __str__(self):
        return (
            f"Payment {self.payment_reference} - "
            f"Order {self.order.order_number} - "
            f"{self.get_status_display()}"
        )

    @property
    def is_successful(self):
        return self.status == self.Status.SUCCESS

    @property
    def is_pending(self):
        return self.status in [
            self.Status.INITIATED,
            self.Status.PENDING
        ]

    def mark_as_successful(self):
        self.status = self.Status.SUCCESS
        self.paid_at = timezone.now()

        self.save(
            update_fields=[
                'status',
                'paid_at',
                'updated_at'
            ]
        )
