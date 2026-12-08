
from django.contrib import admin, messages
from django.db import transaction

from .models import Vendor


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):

    # --------------------------------------------------
    # LIST DISPLAY
    # --------------------------------------------------

    list_display = (
        'business_name',
        'owner',
        'phone_number',
        'email',
        'town',
        'status',
        'approved_at',
        'created_at',
    )

    list_filter = (
        'status',
        'town',
        'county',
        'delivery_available',
        'pickup_available',
        'created_at',
    )

    search_fields = (
        'business_name',
        'business_registration_number',
        'owner__username',
        'owner__email',
        'phone_number',
        'email',
        'town',
        'county',
    )

    ordering = ('-created_at',)

    list_per_page = 25

    # --------------------------------------------------
    # READ-ONLY FIELDS
    # --------------------------------------------------

    readonly_fields = (
        'created_at',
        'updated_at',
        'approved_at',
    )

    # --------------------------------------------------
    # ADMIN ACTIONS
    # --------------------------------------------------

    actions = (
        'approve_vendors',
        'reject_vendors',
    )

    # --------------------------------------------------
    # APPROVE VENDOR APPLICATIONS
    # --------------------------------------------------

    @admin.action(
        description='Approve selected pending vendor applications'
    )
    def approve_vendors(self, request, queryset):

        approved_count = 0
        skipped_count = 0

        pending_vendors = queryset.filter(
            status=Vendor.Status.PENDING
        ).select_related('owner')

        with transaction.atomic():

            for vendor in pending_vendors:

                user = vendor.owner

                # Update vendor application status.
                vendor.status = Vendor.Status.APPROVED
                vendor.rejection_reason = ''

                # Save without restricting update_fields so that
                # model save logic also persists approved_at.
                vendor.save()

                # Activate the vendor account.
                user.is_active = True

                # Ensure the account has the correct role.
                if user.role != 'ADMIN':
                    user.role = 'VENDOR'

                user.save(
                    update_fields=[
                        'is_active',
                        'role',
                    ]
                )

                approved_count += 1

        skipped_count = queryset.count() - approved_count

        if approved_count:
            self.message_user(
                request,
                f'{approved_count} vendor application(s) approved. '
                f'Their accounts are now active.',
                messages.SUCCESS,
            )

        if skipped_count:
            self.message_user(
                request,
                f'{skipped_count} application(s) were skipped because '
                f'they were not pending.',
                messages.WARNING,
            )

    # --------------------------------------------------
    # REJECT VENDOR APPLICATIONS
    # --------------------------------------------------

    @admin.action(
        description='Reject selected pending vendor applications'
    )
    def reject_vendors(self, request, queryset):

        rejected_count = 0
        skipped_count = 0

        pending_vendors = queryset.filter(
            status=Vendor.Status.PENDING
        )

        with transaction.atomic():

            for vendor in pending_vendors:

                vendor.status = Vendor.Status.REJECTED

                if not vendor.rejection_reason:
                    vendor.rejection_reason = (
                        'Application rejected by the administrator.'
                    )

                vendor.save()

                rejected_count += 1

        skipped_count = queryset.count() - rejected_count

        if rejected_count:
            self.message_user(
                request,
                f'{rejected_count} vendor application(s) rejected.',
                messages.SUCCESS,
            )

        if skipped_count:
            self.message_user(
                request,
                f'{skipped_count} application(s) were skipped because '
                f'they were not pending.',
                messages.WARNING,
            )

    # --------------------------------------------------
    # ADMIN FORM ORGANIZATION
    # --------------------------------------------------

    fieldsets = (
        (
            'Business Information',
            {
                'fields': (
                    'business_name',
                    'business_registration_number',
                    'description',
                    'owner',
                    'phone_number',
                    'email',
                    'website',
                )
            },
        ),
        (
            'Business Location',
            {
                'fields': (
                    'address',
                    'landmark',
                    'town',
                    'county',
                    'latitude',
                    'longitude',
                    'google_maps_url',
                )
            },
        ),
        (
            'Business Operations',
            {
                'fields': (
                    'business_hours',
                    'delivery_available',
                    'pickup_available',
                    'service_area',
                )
            },
        ),
        (
            'Application Review',
            {
                'fields': (
                    'status',
                    'rejection_reason',
                    'approved_at',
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
