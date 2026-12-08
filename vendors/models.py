
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class Vendor(models.Model):

    # ==========================================
    # VENDOR APPLICATION STATUS
    # ==========================================

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    # ==========================================
    # VENDOR ACCOUNT
    # ==========================================

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='vendor'
    )

    # ==========================================
    # BUSINESS INFORMATION
    # ==========================================

    business_name = models.CharField(
        max_length=200
    )

    business_registration_number = models.CharField(
        max_length=100,
        blank=True
    )

    description = models.TextField(
        blank=True
    )

    phone_number = models.CharField(
        max_length=20
    )

    email = models.EmailField()

    website = models.URLField(
        blank=True
    )

    # ==========================================
    # BUSINESS LOCATION
    # ==========================================

    address = models.CharField(
        max_length=255
    )

    landmark = models.CharField(
        max_length=255,
        blank=True,
        help_text='A nearby landmark to help customers locate your business.'
    )

    town = models.CharField(
        max_length=100,
        default='Kisii'
    )

    county = models.CharField(
        max_length=100,
        default='Kisii County'
    )

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text='GPS latitude of your business location.'
    )

    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text='GPS longitude of your business location.'
    )

    google_maps_url = models.URLField(
        blank=True,
        help_text='Paste your Google Maps sharing link.'
    )

    # ==========================================
    # BUSINESS OPERATIONS
    # ==========================================

    business_hours = models.CharField(
        max_length=255,
        blank=True,
        help_text='Example: Monday-Saturday, 8:00 AM - 6:00 PM.'
    )

    delivery_available = models.BooleanField(
        default=True
    )

    pickup_available = models.BooleanField(
        default=True
    )

    service_area = models.TextField(
        blank=True,
        help_text='Areas where your business provides delivery services.'
    )

    # ==========================================
    # APPLICATION APPROVAL
    # ==========================================

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True
    )

    rejection_reason = models.TextField(
        blank=True
    )

    # ==========================================
    # TIMESTAMPS
    # ==========================================

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    # ==========================================
    # DATABASE CONFIGURATION
    # ==========================================

    class Meta:

        ordering = ['-created_at']

        indexes = [
            models.Index(
                fields=['status', 'town'],
                name='vendor_status_town_idx'
            ),
        ]

        constraints = [

            # Business names must be unique,
            # regardless of capitalization.
            models.UniqueConstraint(
                Lower('business_name'),
                name='vendor_business_name_ci_unique'
            ),

            # Both GPS coordinates must be provided together.
            models.CheckConstraint(
                condition=(
                    Q(
                        latitude__isnull=True,
                        longitude__isnull=True
                    )
                    |
                    Q(
                        latitude__isnull=False,
                        longitude__isnull=False
                    )
                ),
                name='vendor_coordinates_together'
            ),

            # Latitude must be valid.
            models.CheckConstraint(
                condition=(
                    Q(latitude__isnull=True)
                    |
                    Q(
                        latitude__gte=-90,
                        latitude__lte=90
                    )
                ),
                name='vendor_latitude_valid'
            ),

            # Longitude must be valid.
            models.CheckConstraint(
                condition=(
                    Q(longitude__isnull=True)
                    |
                    Q(
                        longitude__gte=-180,
                        longitude__lte=180
                    )
                ),
                name='vendor_longitude_valid'
            ),
        ]

        verbose_name = 'Vendor'
        verbose_name_plural = 'Vendors'

    # ==========================================
    # MODEL VALIDATION
    # ==========================================

    def clean(self):

        super().clean()

        errors = {}

        # Normalize business name.
        if self.business_name:
            self.business_name = ' '.join(
                self.business_name.split()
            )

        # Validate business name.
        if not self.business_name:
            errors['business_name'] = (
                'Business name is required.'
            )

        # Validate phone number.
        if self.phone_number:
            digits = ''.join(
                character
                for character in self.phone_number
                if character.isdigit()
            )

            if len(digits) < 10 or len(digits) > 13:
                errors['phone_number'] = (
                    'Enter a valid business phone number.'
                )

        # Validate GPS coordinates.
        if (self.latitude is None) != (self.longitude is None):

            errors['latitude'] = (
                'Provide both latitude and longitude, '
                'or leave both empty.'
            )

            errors['longitude'] = (
                'Provide both longitude and latitude, '
                'or leave both empty.'
            )

        if self.latitude is not None:

            if not -90 <= self.latitude <= 90:
                errors['latitude'] = (
                    'Latitude must be between -90 and 90.'
                )

        if self.longitude is not None:

            if not -180 <= self.longitude <= 180:
                errors['longitude'] = (
                    'Longitude must be between -180 and 180.'
                )

        # Approval information.
        if self.status == self.Status.APPROVED:

            if self.approved_at is None:
                self.approved_at = timezone.now()

        else:
            self.approved_at = None

        # Rejection reason should only apply
        # to rejected applications.
        if self.status != self.Status.REJECTED:
            self.rejection_reason = ''

        if errors:
            raise ValidationError(errors)

    # ==========================================
    # SAVE METHOD
    # ==========================================

    def save(self, *args, **kwargs):

        if self.business_name:
            self.business_name = ' '.join(
                self.business_name.split()
            )

        # Set approval timestamp when approved.
        if self.status == self.Status.APPROVED:

            if self.approved_at is None:
                self.approved_at = timezone.now()

        else:
            self.approved_at = None

        # Remove rejection reason when not rejected.
        if self.status != self.Status.REJECTED:
            self.rejection_reason = ''

        super().save(*args, **kwargs)

    # ==========================================
    # HELPER PROPERTIES
    # ==========================================

    @property
    def has_map_location(self):

        return (
            self.latitude is not None
            and self.longitude is not None
        )

    @property
    def map_directions_url(self):

        if self.has_map_location:

            return (
                'https://www.google.com/maps/dir/?api=1'
                f'&destination={self.latitude},{self.longitude}'
            )

        return self.google_maps_url or ''

    @property
    def is_approved(self):

        return self.status == self.Status.APPROVED

    @property
    def is_pending(self):

        return self.status == self.Status.PENDING

    @property
    def is_rejected(self):

        return self.status == self.Status.REJECTED

    @property
    def can_access_dashboard(self):

        return (
            self.status == self.Status.APPROVED
            and self.owner.is_active
        )

    # ==========================================
    # STRING REPRESENTATION
    # ==========================================

    def __str__(self):

        return self.business_name
