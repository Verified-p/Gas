
from django.contrib import admin
from .models import Vendor


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):

    list_display = (
        'business_name',
        'owner',
        'phone_number',
        'town',
        'status',
        'created_at',
    )

    list_filter = (
        'status',
        'town',
        'created_at',
    )

    search_fields = (
        'business_name',
        'owner__username',
        'phone_number',
        'email',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
    )

    actions = [
        'approve_vendors',
        'reject_vendors',
    ]

    @admin.action(description='Approve selected vendor applications')
    def approve_vendors(self, request, queryset):

        count = 0

        for vendor in queryset:
            vendor.status = Vendor.Status.APPROVED
            vendor.save(update_fields=['status', 'updated_at'])

            user = vendor.owner

            if user.role != 'ADMIN':
                user.role = 'VENDOR'
                user.save(update_fields=['role'])

            count += 1

        self.message_user(
            request,
            f'{count} vendor application(s) approved successfully.'
        )

    @admin.action(description='Reject selected vendor applications')
    def reject_vendors(self, request, queryset):

        count = 0

        for vendor in queryset:
            vendor.status = Vendor.Status.REJECTED
            vendor.save(update_fields=['status', 'updated_at'])

            user = vendor.owner

            if user.role == 'VENDOR':
                user.role = 'CUSTOMER'
                user.save(update_fields=['role'])

            count += 1

        self.message_user(
            request,
            f'{count} vendor application(s) rejected.'
        )
