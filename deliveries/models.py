
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from orders.models import Order


class Delivery(models.Model):

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ASSIGNED = 'ASSIGNED', 'Assigned'
        PICKED_UP = 'PICKED_UP', 'Picked Up'
        IN_TRANSIT = 'IN_TRANSIT', 'In Transit'
        DELIVERED = 'DELIVERED', 'Delivered'
        FAILED = 'FAILED', 'Failed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    # The order associated with this delivery.
    # Each order can have only one delivery record.
    order = models.OneToOneField(
        Order,
        on_delete=models.PROTECT,
        related_name='delivery'
    )

    # Rider responsible for delivering the order.
    # This can remain empty until an administrator assigns a rider.
    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='assigned_deliveries',
        null=True,
        blank=True,
        limit_choices_to={'role': 'RIDER'}
    )

    # Unique tracking reference for customers and riders.
    tracking_number = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    # Delivery progress.
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    # Snapshot of the vendor's pickup address.
    pickup_address = models.CharField(
        max_length=255,
        blank=True
    )

    # Snapshot of the customer's delivery information.
    recipient_name = models.CharField(
        max_length=150
    )

    delivery_phone = models.CharField(
        max_length=20
    )

    delivery_address = models.CharField(
        max_length=255
    )

    delivery_town = models.CharField(
        max_length=100,
        default='Kisii'
    )

    # Important delivery timestamps.
    assigned_at = models.DateTimeField(
        null=True,
        blank=True
    )

    picked_up_at = models.DateTimeField(
        null=True,
        blank=True
    )

    delivered_at = models.DateTimeField(
        null=True,
        blank=True
    )

    # Explanation when a delivery fails.
    failure_reason = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Delivery'
        verbose_name_plural = 'Deliveries'
        indexes = [
            models.Index(
                fields=['status', 'created_at'],
                name='delivery_status_date_idx'
            ),
            models.Index(
                fields=['rider', 'status'],
                name='delivery_rider_status_idx'
            ),
        ]

    def clean(self):
        super().clean()

        # Ensure that only users with the RIDER role
        # can be assigned to a delivery.
        if self.rider and self.rider.role != 'RIDER':
            raise ValidationError({
                'rider': 'Only registered riders can be assigned deliveries.'
            })

    def save(self, *args, **kwargs):

        # Automatically copy order information when
        # a delivery is first created.
        if self.order_id:
            if not self.pickup_address:
                self.pickup_address = self.order.vendor.address

            if not self.recipient_name:
                self.recipient_name = self.order.recipient_name

            if not self.delivery_phone:
                self.delivery_phone = self.order.delivery_phone

            if not self.delivery_address:
                self.delivery_address = self.order.delivery_address

            if not self.delivery_town:
                self.delivery_town = self.order.delivery_town

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Delivery {self.tracking_number} - Order {self.order.order_number}"

    @property
    def is_completed(self):
        return self.status == self.Status.DELIVERED

    @property
    def is_assigned(self):
        return self.rider is not None
