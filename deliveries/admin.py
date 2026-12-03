
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Delivery


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):

    list_display = (
        'tracking_number',
        'get_order_number',
        'get_customer',
        'get_vendor',
        'rider',
        'status',
        'created_at',
        'delivered_at',
    )

    list_filter = (
        'status',
        'created_at',
        'assigned_at',
        'delivered_at',
    )

    search_fields = (
        'tracking_number',
        'order__order_number',
        'order__customer__username',
        'order__customer__email',
        'recipient_name',
        'delivery_phone',
        'delivery_address',
        'rider__username',
    )

    readonly_fields = (
        'tracking_number',
        'created_at',
        'updated_at',
        'assigned_at',
        'picked_up_at',
        'delivered_at',
    )

    autocomplete_fields = (
        'order',
        'rider',
    )

    list_per_page = 25

    fieldsets = (
        ('Delivery Information', {
            'fields': (
                'order',
                'tracking_number',
                'status',
                'rider',
            )
        }),

        ('Pickup Information', {
            'fields': (
                'pickup_address',
            )
        }),

        ('Customer Information', {
            'fields': (
                'recipient_name',
                'delivery_phone',
                'delivery_address',
                'delivery_town',
            )
        }),

        ('Delivery Progress', {
            'fields': (
                'assigned_at',
                'picked_up_at',
                'delivered_at',
                'failure_reason',
            )
        }),

        ('Record Information', {
            'fields': (
                'created_at',
                'updated_at',
            )
        }),
    )

    def get_order_number(self, obj):
        return obj.order.order_number

    get_order_number.short_description = 'Order Number'

    def get_customer(self, obj):
        return obj.order.customer.username

    get_customer.short_description = 'Customer'

    def get_vendor(self, obj):
        return obj.order.vendor.business_name

    get_vendor.short_description = 'Vendor'

    def formfield_for_foreignkey(self, db_field, request, **kwargs):

        if db_field.name == 'rider':
            kwargs['queryset'] = (
                db_field.related_model.objects.filter(role='RIDER')
            )

        return super().formfield_for_foreignkey(
            db_field,
            request,
            **kwargs
        )

    def save_model(self, request, obj, form, change):

        if obj.rider:
            if obj.rider.role != 'RIDER':
                raise ValidationError(
                    'Only registered riders can be assigned deliveries.'
                )

            if not change or 'rider' in form.changed_data:
                if obj.rider_id:
                    obj.assigned_at = timezone.now()

                if obj.status == Delivery.Status.PENDING:
                    obj.status = Delivery.Status.ASSIGNED

        super().save_model(request, obj, form, change)
