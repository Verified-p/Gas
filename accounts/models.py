
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class GasLinkUserManager(UserManager):

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', 'ADMIN')
        return super().create_superuser(
            username,
            email,
            password,
            **extra_fields
        )


class User(AbstractUser):

    class Role(models.TextChoices):
        CUSTOMER = 'CUSTOMER', 'Customer'
        VENDOR = 'VENDOR', 'Vendor'
        RIDER = 'RIDER', 'Rider'
        ADMIN = 'ADMIN', 'Administrator'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER
    )

    phone_number = models.CharField(
        max_length=20,
        blank=True
    )

    address = models.CharField(
        max_length=255,
        blank=True
    )

    city = models.CharField(
        max_length=100,
        default='Kisii',
        blank=True
    )

    date_updated = models.DateTimeField(auto_now=True)

    objects = GasLinkUserManager()

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
