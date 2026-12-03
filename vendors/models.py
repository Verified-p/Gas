
from django.conf import settings
from django.db import models


class Vendor(models.Model):

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='vendor'
    )

    business_name = models.CharField(max_length=200)

    business_registration_number = models.CharField(
        max_length=100,
        blank=True
    )

    phone_number = models.CharField(max_length=20)

    email = models.EmailField()

    address = models.CharField(max_length=255)

    town = models.CharField(
        max_length=100,
        default='Kisii'
    )

    description = models.TextField(
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.business_name
