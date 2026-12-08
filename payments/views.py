
import base64
import json
import logging
import re
from decimal import Decimal, InvalidOperation

import requests

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from orders.models import Order
from .forms import PaymentMethodForm
from .models import Payment


logger = logging.getLogger(__name__)


# =========================================================
# MPESA CONFIGURATION
# =========================================================

def get_mpesa_base_url():

    environment = getattr(
        settings,
        'MPESA_ENVIRONMENT',
        'sandbox'
    ).lower()

    if environment == 'production':
        return 'https://api.safaricom.co.ke'

    return 'https://sandbox.safaricom.co.ke'


# =========================================================
# GET MPESA ACCESS TOKEN
# =========================================================

def get_mpesa_access_token():

    consumer_key = getattr(
        settings,
        'MPESA_CONSUMER_KEY',
        ''
    )

    consumer_secret = getattr(
        settings,
        'MPESA_CONSUMER_SECRET',
        ''
    )

    if not consumer_key or not consumer_secret:
        raise ValueError(
            'M-Pesa consumer credentials are not configured.'
        )

    credentials = base64.b64encode(
        f'{consumer_key}:{consumer_secret}'.encode()
    ).decode()

    response = requests.get(
        f'{get_mpesa_base_url()}/oauth/v1/generate',
        params={
            'grant_type': 'client_credentials'
        },
        headers={
            'Authorization': f'Basic {credentials}'
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    token = result.get('access_token')

    if not token:
        raise ValueError(
            'Safaricom did not return an access token.'
        )

    return token


# =========================================================
# GENERATE MPESA STK PASSWORD
# =========================================================

def generate_mpesa_password():

    shortcode = getattr(
        settings,
        'MPESA_SHORTCODE',
        ''
    )

    passkey = getattr(
        settings,
        'MPESA_PASSKEY',
        ''
    )

    if not shortcode or not passkey:
        raise ValueError(
            'M-Pesa shortcode or passkey is not configured.'
        )

    timestamp = timezone.now().strftime(
        '%Y%m%d%H%M%S'
    )

    password_string = (
        f'{shortcode}{passkey}{timestamp}'
    )

    password = base64.b64encode(
        password_string.encode()
    ).decode()

    return password, timestamp


# =========================================================
# NORMALIZE KENYAN PHONE NUMBER
# =========================================================

def normalize_phone(phone):

    phone = re.sub(
        r'[\s\-()]',
        '',
        str(phone)
    )

    if phone.startswith('+254'):
        phone = phone[1:]

    elif phone.startswith('0'):
        phone = '254' + phone[1:]

    if not re.fullmatch(r'254[17]\d{8}', phone):
        raise ValueError(
            'Invalid Kenyan mobile phone number.'
        )

    return phone


# =========================================================
# UPDATE ORDER PAYMENT STATUS SAFELY
# =========================================================

def refresh_order_payment_status(order):

    """
    Recalculate an order's payment status using its payment records.

    A successful payment always takes priority.
    Pending attempts take priority over failed attempts.
    """

    if order.payments.filter(
        status=Payment.Status.SUCCESS
    ).exists():

        new_status = Order.PaymentStatus.PAID

    elif order.payments.filter(
        status__in=[
            Payment.Status.INITIATED,
            Payment.Status.PENDING
        ]
    ).exists():

        new_status = Order.PaymentStatus.PENDING

    elif order.payments.filter(
        status__in=[
            Payment.Status.FAILED,
            Payment.Status.CANCELLED
        ]
    ).exists():

        new_status = Order.PaymentStatus.FAILED

    else:

        new_status = Order.PaymentStatus.UNPAID

    if order.payment_status != new_status:

        order.payment_status = new_status

        order.save(
            update_fields=[
                'payment_status',
                'updated_at'
            ]
        )


# =========================================================
# INITIATE MPESA STK PUSH
# =========================================================

def initiate_mpesa_payment(payment):

    callback_url = getattr(
        settings,
        'MPESA_CALLBACK_URL',
        ''
    )

    shortcode = getattr(
        settings,
        'MPESA_SHORTCODE',
        ''
    )

    if not shortcode:
        raise ValueError(
            'M-Pesa shortcode is not configured.'
        )

    if not callback_url.startswith('https://'):
        raise ValueError(
            'A publicly accessible HTTPS M-Pesa callback URL is required.'
        )

    # Normalize phone before sending it to Safaricom.
    payment.phone_number = normalize_phone(
        payment.phone_number
    )

    # Daraja STK Push accepts whole Kenyan shillings.
    if payment.amount != payment.amount.to_integral_value():
        raise ValueError(
            'M-Pesa payments must use a whole Kenyan shilling amount.'
        )

    if payment.amount <= 0:
        raise ValueError(
            'Payment amount must be greater than zero.'
        )

    token = get_mpesa_access_token()

    password, timestamp = generate_mpesa_password()

    amount = int(payment.amount)

    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,

        'TransactionType': getattr(
            settings,
            'MPESA_TRANSACTION_TYPE',
            'CustomerPayBillOnline'
        ),

        'Amount': amount,
        'PartyA': payment.phone_number,
        'PartyB': shortcode,
        'PhoneNumber': payment.phone_number,
        'CallBackURL': callback_url,

        'AccountReference': f'GASLINK-{payment.order_id}',

        'TransactionDesc': 'GASLINK LPG Order Payment',
    }

    response = requests.post(
        (
            f'{get_mpesa_base_url()}'
            '/mpesa/stkpush/v1/processrequest'
        ),
        json=payload,
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if str(result.get('ResponseCode')) != '0':

        raise ValueError(
            result.get(
                'ResponseDescription',
                'Safaricom could not initiate the payment.'
            )
        )

    checkout_request_id = result.get(
        'CheckoutRequestID'
    )

    if not checkout_request_id:
        raise ValueError(
            'Safaricom did not return a checkout request ID.'
        )

    payment.merchant_request_id = result.get(
        'MerchantRequestID'
    )

    payment.checkout_request_id = checkout_request_id

    payment.status = Payment.Status.PENDING

    payment.result_code = ''

    payment.result_description = result.get(
        'ResponseDescription',
        'STK Push request sent successfully.'
    )

    payment.save(
        update_fields=[
            'phone_number',
            'merchant_request_id',
            'checkout_request_id',
            'status',
            'result_code',
            'result_description',
            'updated_at'
        ]
    )

    # The order is awaiting payment confirmation.
    order = payment.order

    order.payment_status = Order.PaymentStatus.PENDING

    order.save(
        update_fields=[
            'payment_status',
            'updated_at'
        ]
    )

    return result


# =========================================================
# PAYMENT PAGE
# =========================================================


@login_required
def payment_page(request, order_id):
    """
    Securely handle payment for an individual customer order.

    Prevents duplicate active payment attempts and allows a new
    attempt after a previous payment has failed.
    """

    order = get_object_or_404(
        Order.objects.select_related(
            'customer',
            'vendor'
        ),
        pk=order_id,
        customer=request.user
    )

    # -----------------------------------------------------
    # 1. PREVENT PAYMENT FOR CANCELLED ORDERS
    # -----------------------------------------------------

    if order.status == Order.Status.CANCELLED:
        messages.error(
            request,
            'Payment cannot be made for a cancelled order.'
        )
        return redirect('orders:order_list')

    # -----------------------------------------------------
    # 2. CHECK WHETHER THE ORDER IS ALREADY PAID
    # -----------------------------------------------------

    if order.payment_status == Order.PaymentStatus.PAID:

        successful_payment = order.payments.filter(
            status=Payment.Status.SUCCESS
        ).order_by('-created_at').first()

        messages.info(
            request,
            'This order has already been paid successfully.'
        )

        if successful_payment:
            return redirect(
                'payments:success',
                payment_reference=successful_payment.payment_reference
            )

        return redirect('orders:order_list')

    # -----------------------------------------------------
    # 3. CHECK FOR AN EXISTING ACTIVE PAYMENT
    # -----------------------------------------------------

    existing_active_payment = order.payments.filter(
        status__in=[
            Payment.Status.INITIATED,
            Payment.Status.PENDING
        ]
    ).order_by('-created_at').first()

    # Do not display another payment form when a payment
    # is already awaiting confirmation or cash collection.
    if existing_active_payment:

        messages.info(
            request,
            'A payment attempt already exists for this order. '
            'Please check its current status before trying again.'
        )

        return redirect(
            'payments:success',
            payment_reference=existing_active_payment.payment_reference
        )

    # -----------------------------------------------------
    # 4. PAYMENT FORM
    # -----------------------------------------------------

    form = PaymentMethodForm(
        request.POST or None
    )

    if request.method == 'POST':

        if form.is_valid():

            method = form.cleaned_data['method']

            phone_number = form.cleaned_data.get(
                'phone_number',
                ''
            )

            # -------------------------------------------------
            # 5. VALIDATE ORDER AMOUNT
            # -------------------------------------------------

            if (
                order.total_amount is None
                or order.total_amount <= 0
            ):
                messages.error(
                    request,
                    'This order has an invalid payment amount. '
                    'Please contact support.'
                )
                return redirect('orders:order_list')

            if (
                method == Payment.Method.MPESA
                and order.total_amount != order.total_amount.to_integral_value()
            ):
                messages.error(
                    request,
                    'This order total contains cents. '
                    'M-Pesa requires a whole KSh amount. '
                    'Please contact support.'
                )
                return redirect('orders:order_list')

            # -------------------------------------------------
            # 6. CREATE PAYMENT RECORD SAFELY
            # -------------------------------------------------

            payment = None

            with transaction.atomic():

                locked_order = Order.objects.select_for_update().get(
                    pk=order.pk,
                    customer=request.user
                )

                # Check whether another request has already
                # completed payment.
                if (
                    locked_order.payment_status
                    == Order.PaymentStatus.PAID
                ):

                    successful_payment = locked_order.payments.filter(
                        status=Payment.Status.SUCCESS
                    ).order_by('-created_at').first()

                    if successful_payment:
                        return redirect(
                            'payments:success',
                            payment_reference=successful_payment.payment_reference
                        )

                    messages.info(
                        request,
                        'This order has already been paid.'
                    )

                    return redirect('orders:order_list')

                # Check again for an active payment attempt.
                existing_active_payment = locked_order.payments.filter(
                    status__in=[
                        Payment.Status.INITIATED,
                        Payment.Status.PENDING
                    ]
                ).order_by('-created_at').first()

                if existing_active_payment:

                    messages.info(
                        request,
                        'A payment request already exists for this order. '
                        'Please check its status.'
                    )

                    return redirect(
                        'payments:success',
                        payment_reference=existing_active_payment.payment_reference
                    )

                # Create a new payment record.
                payment = Payment.objects.create(
                    order=locked_order,
                    method=method,
                    amount=locked_order.total_amount,
                    currency='KES',
                    phone_number=(
                        phone_number
                        if method == Payment.Method.MPESA
                        else ''
                    ),
                    status=(
                        Payment.Status.PENDING
                        if method == Payment.Method.COD
                        else Payment.Status.INITIATED
                    )
                )

                # Both methods are awaiting completion.
                locked_order.payment_status = (
                    Order.PaymentStatus.PENDING
                )

                locked_order.save(
                    update_fields=[
                        'payment_status',
                        'updated_at'
                    ]
                )

            # -------------------------------------------------
            # 7. CASH ON DELIVERY
            # -------------------------------------------------

            if method == Payment.Method.COD:

                messages.success(
                    request,
                    'Your order has been placed with Cash on Delivery. '
                    'Payment is awaiting collection.'
                )

                return redirect(
                    'payments:success',
                    payment_reference=payment.payment_reference
                )

            # -------------------------------------------------
            # 8. M-PESA STK PUSH
            # -------------------------------------------------

            try:

                initiate_mpesa_payment(payment)

                messages.success(
                    request,
                    'M-Pesa payment request sent successfully. '
                    'Check your phone and enter your M-Pesa PIN.'
                )

                return redirect(
                    'payments:success',
                    payment_reference=payment.payment_reference
                )

            except (
                requests.RequestException,
                ValueError
            ) as error:

                logger.exception(
                    'M-Pesa payment initiation failed for payment %s.',
                    payment.payment_reference
                )

                with transaction.atomic():

                    locked_order = Order.objects.select_for_update().get(
                        pk=payment.order_id
                    )

                    locked_payment = Payment.objects.select_for_update().get(
                        pk=payment.pk
                    )

                    # Never overwrite a payment already confirmed
                    # by a successful callback.
                    if locked_payment.status != Payment.Status.SUCCESS:

                        locked_payment.status = Payment.Status.FAILED

                        locked_payment.result_description = str(error)

                        locked_payment.save(
                            update_fields=[
                                'status',
                                'result_description',
                                'updated_at'
                            ]
                        )

                    refresh_order_payment_status(
                        locked_order
                    )

                messages.error(
                    request,
                    'We could not initiate your M-Pesa payment. '
                    'Please try again.'
                )

                return redirect(
                    'payments:failed',
                    payment_reference=payment.payment_reference
                )

    # -----------------------------------------------------
    # 9. DISPLAY PAYMENT PAGE
    # -----------------------------------------------------

    context = {
        'order': order,
        'form': form,
    }

    return render(
        request,
        'payment_page.html',
        context
    )



# =========================================================
# MPESA CALLBACK
# =========================================================

@csrf_exempt
@require_POST
def mpesa_callback(request):

    """
    Receives the Safaricom Daraja STK Push callback.

    IMPORTANT:
    This endpoint validates transaction details but does not independently
    authenticate the callback sender. Production deployments must also
    implement server-to-server STK Query reconciliation.
    """

    try:

        callback = json.loads(
            request.body.decode('utf-8')
        )

        stk_callback = (
            callback.get('Body', {})
            .get('stkCallback', {})
        )

        checkout_request_id = stk_callback.get(
            'CheckoutRequestID'
        )

        result_code = stk_callback.get(
            'ResultCode'
        )

        if not checkout_request_id:

            logger.warning(
                'M-Pesa callback has no checkout request ID.'
            )

            return JsonResponse(
                {
                    'ResultCode': 0,
                    'ResultDesc': 'Accepted'
                }
            )

        # Find the payment associated with this Safaricom request.
        payment_reference = Payment.objects.filter(
            checkout_request_id=checkout_request_id
        ).values_list(
            'pk',
            flat=True
        ).first()

        if not payment_reference:

            logger.warning(
                'Unknown M-Pesa checkout request: %s',
                checkout_request_id
            )

            return JsonResponse(
                {
                    'ResultCode': 0,
                    'ResultDesc': 'Accepted'
                }
            )

        with transaction.atomic():

            # Lock the order first, then the payment.
            initial_payment = Payment.objects.only(
                'order_id'
            ).get(
                pk=payment_reference
            )

            order = Order.objects.select_for_update().get(
                pk=initial_payment.order_id
            )

            payment = Payment.objects.select_for_update().get(
                pk=payment_reference
            )

            # Ignore duplicate callbacks for completed payments.
            if payment.status == Payment.Status.SUCCESS:

                return JsonResponse(
                    {
                        'ResultCode': 0,
                        'ResultDesc': 'Already processed'
                    }
                )

            payment.callback_data = callback

            payment.result_code = str(result_code)

            payment.result_description = stk_callback.get(
                'ResultDesc',
                ''
            )

            # -------------------------------------------------
            # SUCCESSFUL MPESA CALLBACK
            # -------------------------------------------------

            if str(result_code) == '0':

                metadata_items = (
                    stk_callback.get(
                        'CallbackMetadata',
                        {}
                    ).get(
                        'Item',
                        []
                    )
                )

                metadata = {
                    item.get('Name'): item.get('Value')
                    for item in metadata_items
                    if item.get('Name')
                }

                receipt = metadata.get(
                    'MpesaReceiptNumber'
                )

                amount = metadata.get(
                    'Amount'
                )

                phone = metadata.get(
                    'PhoneNumber'
                )

                # Validate the amount.
                try:

                    callback_amount = Decimal(
                        str(amount)
                    )

                    valid_amount = (
                        callback_amount == payment.amount
                    )

                except (
                    InvalidOperation,
                    TypeError,
                    ValueError
                ):

                    valid_amount = False

                # Validate the phone number.
                valid_phone = False

                if phone is not None:

                    try:

                        valid_phone = (
                            normalize_phone(phone)
                            == payment.phone_number
                        )

                    except ValueError:

                        valid_phone = False

                # Do not mark the payment successful if details
                # are incomplete or inconsistent.
                if (
                    not receipt
                    or not valid_amount
                    or not valid_phone
                ):

                    payment.status = Payment.Status.PENDING

                    payment.result_description = (
                        'Successful callback received, but transaction '
                        'details require further verification.'
                    )

                    payment.save()

                    logger.warning(
                        'M-Pesa callback requires verification: %s',
                        payment.payment_reference
                    )

                    return JsonResponse(
                        {
                            'ResultCode': 0,
                            'ResultDesc': 'Accepted for verification'
                        }
                    )

                # Ensure this receipt has not been used elsewhere.
                duplicate_receipt = Payment.objects.filter(
                    mpesa_receipt_number=receipt
                ).exclude(
                    pk=payment.pk
                ).exists()

                if duplicate_receipt:

                    logger.error(
                        'Duplicate M-Pesa receipt detected: %s',
                        receipt
                    )

                    payment.status = Payment.Status.FAILED

                    payment.result_description = (
                        'Duplicate M-Pesa receipt detected. '
                        'Manual verification is required.'
                    )

                    payment.save()

                    refresh_order_payment_status(order)

                    return JsonResponse(
                        {
                            'ResultCode': 0,
                            'ResultDesc': 'Accepted for verification'
                        }
                    )

                # Save the confirmed payment.
                payment.status = Payment.Status.SUCCESS

                payment.mpesa_receipt_number = receipt

                payment.paid_at = timezone.now()

                payment.save()

                # The order is now paid.
                order.payment_status = Order.PaymentStatus.PAID

                order.save(
                    update_fields=[
                        'payment_status',
                        'updated_at'
                    ]
                )

                # If another payment for this order also succeeds,
                # it must be investigated as a possible duplicate charge.
                other_successful_payments = order.payments.filter(
                    status=Payment.Status.SUCCESS
                ).exclude(
                    pk=payment.pk
                ).exists()

                if other_successful_payments:

                    logger.critical(
                        'Multiple successful payments detected for order %s. '
                        'Review for possible duplicate charge.',
                        order.order_number
                    )

                logger.info(
                    'M-Pesa payment successful. Reference: %s, Receipt: %s',
                    payment.payment_reference,
                    receipt
                )

            # -------------------------------------------------
            # FAILED / CANCELLED MPESA CALLBACK
            # -------------------------------------------------

            else:

                payment.status = Payment.Status.FAILED

                payment.save()

                # Recalculate the order status. Another active or
                # successful payment must not be overwritten.
                refresh_order_payment_status(order)

                logger.warning(
                    'M-Pesa payment failed. Reference: %s, Code: %s',
                    payment.payment_reference,
                    result_code
                )

        return JsonResponse(
            {
                'ResultCode': 0,
                'ResultDesc': 'Accepted'
            }
        )

    except json.JSONDecodeError:

        logger.exception(
            'Invalid JSON received at M-Pesa callback endpoint.'
        )

        return JsonResponse(
            {
                'ResultCode': 1,
                'ResultDesc': 'Invalid callback data'
            },
            status=400
        )

    except Exception:

        logger.exception(
            'Unexpected error while processing M-Pesa callback.'
        )

        return JsonResponse(
            {
                'ResultCode': 1,
                'ResultDesc': 'Callback processing failed'
            },
            status=500
        )


# =========================================================
# PAYMENT SUCCESS / PENDING PAGE
# =========================================================

@login_required
def payment_success(request, payment_reference):

    payment = get_object_or_404(
        Payment.objects.select_related(
            'order',
            'order__vendor'
        ),
        payment_reference=payment_reference,
        order__customer=request.user
    )

    return render(
        request,
        'payment_success.html',
        {
            'payment': payment,
            'order': payment.order,
        }
    )


# =========================================================
# PAYMENT FAILED PAGE
# =========================================================

@login_required
def payment_failed(request, payment_reference):

    payment = get_object_or_404(
        Payment.objects.select_related(
            'order',
            'order__vendor'
        ),
        payment_reference=payment_reference,
        order__customer=request.user
    )

    return render(
        request,
        'payment_failed.html',
        {
            'payment': payment,
            'order': payment.order,
        }
    )


# =========================================================
# CUSTOMER PAYMENT HISTORY
# =========================================================

@login_required
def payment_history(request):

    payments = Payment.objects.filter(
        order__customer=request.user
    ).select_related(
        'order',
        'order__vendor'
    ).order_by(
        '-created_at'
    )

    total_payments = payments.count()

    successful_payments = payments.filter(
        status=Payment.Status.SUCCESS
    ).count()

    pending_payments = payments.filter(
        status__in=[
            Payment.Status.INITIATED,
            Payment.Status.PENDING
        ]
    ).count()

    failed_payments = payments.filter(
        status=Payment.Status.FAILED
    ).count()

    context = {
        'payments': payments,
        'total_payments': total_payments,
        'successful_payments': successful_payments,
        'pending_payments': pending_payments,
        'failed_payments': failed_payments,
    }

    return render(
        request,
        'payment_history.html',
        context
    )
