
from django.contrib import admin
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):

    list_display = (
        'payment_reference',
        'order',
        'method',
        'amount',
        'phone_number',
        'status',
        'mpesa_receipt_number',
        'created_at',
        'paid_at',
    )

    list_filter = (
        'method',
        'status',
        'created_at',
    )

    search_fields = (
        'payment_reference',
        'order__order_number',
        'phone_number',
        'mpesa_receipt_number',
        'checkout_request_id',
        'merchant_request_id',
    )

    readonly_fields = (
        'payment_reference',
        'merchant_request_id',
        'checkout_request_id',
        'mpesa_receipt_number',
        'result_code',
        'result_description',
        'callback_data',
        'paid_at',
        'created_at',
        'updated_at',
    )

    ordering = ('-created_at',)

    list_per_page = 25
