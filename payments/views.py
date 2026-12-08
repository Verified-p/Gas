
import base64
import json
import logging
import re
import time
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
# CUSTOM MPESA EXCEPTIONS
# =========================================================

class MpesaPaymentUncertainError(Exception):
    """
    Raised when an STK request may have reached Safaricom,
    but Django did not receive a reliable response.

    Such payments must remain pending until reconciled.
    """


# =========================================================
# MPESA CONFIGURATION
# =========================================================

def get_mpesa_base_url():
    """
    Return the correct Safaricom API URL.
    """

    environment = str(
        getattr(settings, 'MPESA_ENVIRONMENT', 'sandbox')
    ).strip().lower()

    if environment == 'production':
        return 'https://api.safaricom.co.ke'

    if environment == 'sandbox':
        return 'https://sandbox.safaricom.co.ke'

    raise ValueError(
        'Invalid MPESA_ENVIRONMENT. Use sandbox or production.'
    )


def get_mpesa_timeout():
    """
    Return the configured connection and read timeouts.
    """

    connect_timeout = getattr(
        settings,
        'MPESA_CONNECT_TIMEOUT',
        10
    )

    read_timeout = getattr(
        settings,
        'MPESA_READ_TIMEOUT',
        30
    )

    return (
        int(connect_timeout),
        int(read_timeout)
    )


# =========================================================
# GET MPESA ACCESS TOKEN
# =========================================================

def get_mpesa_access_token():
    """
    Generate a Safaricom Daraja OAuth access token.

    OAuth is a GET request, so controlled retries are permitted.
    STK Push requests are never automatically retried.
    """

    consumer_key = str(
        getattr(settings, 'MPESA_CONSUMER_KEY', '')
    ).strip()

    consumer_secret = str(
        getattr(settings, 'MPESA_CONSUMER_SECRET', '')
    ).strip()

    if not consumer_key or not consumer_secret:
        raise ValueError(
            'M-Pesa consumer credentials are not configured.'
        )

    credentials = base64.b64encode(
        f'{consumer_key}:{consumer_secret}'.encode('utf-8')
    ).decode('utf-8')

    url = (
        f'{get_mpesa_base_url()}'
        '/oauth/v1/generate'
    )

    headers = {
        'Authorization': f'Basic {credentials}',
        'Accept': 'application/json',
    }

    last_error = None

    for attempt in range(1, 4):

        try:

            response = requests.get(
                url,
                params={
                    'grant_type': 'client_credentials'
                },
                headers=headers,
                timeout=get_mpesa_timeout()
            )

            # Invalid credentials or another client-side
            # rejection should not be retried repeatedly.
            if 400 <= response.status_code < 500:

                logger.error(
                    'Safaricom OAuth rejected the request. HTTP %s.',
                    response.status_code
                )

                raise ValueError(
                    'Safaricom rejected the OAuth request. '
                    'Check your sandbox consumer credentials.'
                )

            response.raise_for_status()

            result = response.json()

            access_token = result.get('access_token')

            if not access_token:

                logger.error(
                    'Safaricom OAuth response did not contain an access token.'
                )

                raise ValueError(
                    'Safaricom did not return an access token.'
                )

            logger.info(
                'Safaricom OAuth token generated successfully.'
            )

            return access_token

        except ValueError:
            raise

        except requests.exceptions.RequestException as error:

            last_error = error

            logger.warning(
                'Safaricom OAuth attempt %s failed: %s.',
                attempt,
                type(error).__name__
            )

            if attempt < 3:
                time.sleep(attempt * 2)

        except (json.JSONDecodeError, requests.exceptions.JSONDecodeError):

            raise ValueError(
                'Safaricom returned an invalid OAuth response.'
            )

    raise ValueError(
        'Unable to obtain an M-Pesa access token. '
        'Check your internet connection and Daraja credentials. '
        f'Last error: {type(last_error).__name__ if last_error else "Unknown"}'
    )


# =========================================================
# GENERATE MPESA STK PASSWORD
# =========================================================

def generate_mpesa_password():
    """
    Generate the password required by the Daraja STK Push API.

    The timestamp uses the configured Africa/Nairobi timezone.
    """

    shortcode = str(
        getattr(settings, 'MPESA_SHORTCODE', '')
    ).strip()

    passkey = str(
        getattr(settings, 'MPESA_PASSKEY', '')
    ).strip()

    if not shortcode or not passkey:
        raise ValueError(
            'M-Pesa shortcode or passkey is not configured.'
        )

    # Use Kenya local time for the Daraja timestamp.
    timestamp = timezone.localtime().strftime(
        '%Y%m%d%H%M%S'
    )

    password_string = (
        f'{shortcode}{passkey}{timestamp}'
    )

    password = base64.b64encode(
        password_string.encode('utf-8')
    ).decode('utf-8')

    return password, timestamp


# =========================================================
# NORMALIZE KENYAN PHONE NUMBER
# =========================================================

def normalize_phone(phone):
    """
    Convert common Kenyan phone formats to 254XXXXXXXXX.

    Examples:
        0712345678  -> 254712345678
        +254712345678 -> 254712345678
        254712345678  -> 254712345678
    """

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
            'Invalid Kenyan mobile phone number. '
            'Use a valid 07XXXXXXXX or 01XXXXXXXX number.'
        )

    return phone


# =========================================================
# UPDATE ORDER PAYMENT STATUS
# =========================================================

def refresh_order_payment_status(order):
    """
    Recalculate an order's payment status from its payment records.

    Priority:
        1. Successful payment
        2. Pending or initiated payment
        3. Failed or cancelled payment
        4. Unpaid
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
    """
    Initiate one M-Pesa STK Push request.

    IMPORTANT:
    This function does not automatically retry STK Push POST requests.
    A timeout after sending a request may mean Safaricom received it.
    """

    callback_url = str(
        getattr(settings, 'MPESA_CALLBACK_URL', '')
    ).strip()

    shortcode = str(
        getattr(settings, 'MPESA_SHORTCODE', '')
    ).strip()

    transaction_type = str(
        getattr(
            settings,
            'MPESA_TRANSACTION_TYPE',
            'CustomerPayBillOnline'
        )
    ).strip()

    # -----------------------------------------------------
    # 1. VALIDATE CONFIGURATION
    # -----------------------------------------------------

    if not shortcode:
        raise ValueError(
            'M-Pesa shortcode is not configured.'
        )

    if not callback_url.startswith('https://'):
        raise ValueError(
            'A publicly accessible HTTPS M-Pesa callback URL is required.'
        )

    if transaction_type not in (
        'CustomerPayBillOnline',
        'CustomerBuyGoodsOnline'
    ):
        raise ValueError(
            'Invalid M-Pesa transaction type.'
        )

    # -----------------------------------------------------
    # 2. VALIDATE PHONE NUMBER
    # -----------------------------------------------------

    phone_number = normalize_phone(
        payment.phone_number
    )

    # -----------------------------------------------------
    # 3. VALIDATE PAYMENT AMOUNT
    # -----------------------------------------------------

    try:

        amount_decimal = Decimal(
            str(payment.amount)
        )

    except (InvalidOperation, TypeError, ValueError):

        raise ValueError(
            'Invalid M-Pesa payment amount.'
        )

    if not amount_decimal.is_finite() or amount_decimal <= 0:
        raise ValueError(
            'Payment amount must be greater than zero.'
        )

    if amount_decimal != amount_decimal.to_integral_value():
        raise ValueError(
            'M-Pesa payments must use whole Kenyan shillings.'
        )

    amount = int(amount_decimal)

    # -----------------------------------------------------
    # 4. OBTAIN SAFARICOM ACCESS TOKEN
    # -----------------------------------------------------

    token = get_mpesa_access_token()

    # -----------------------------------------------------
    # 5. GENERATE PASSWORD AND TIMESTAMP
    # -----------------------------------------------------

    password, timestamp = generate_mpesa_password()

    # -----------------------------------------------------
    # 6. PREPARE STK PUSH PAYLOAD
    # -----------------------------------------------------

    # Keep AccountReference short and readable.
    order_reference = str(payment.order_id).replace('-', '')[:8]

    account_reference = f'GAS-{order_reference}'

    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': transaction_type,
        'Amount': amount,
        'PartyA': phone_number,
        'PartyB': shortcode,
        'PhoneNumber': phone_number,
        'CallBackURL': callback_url,
        'AccountReference': account_reference,
        'TransactionDesc': 'GASLINK ORDER',
    }

    # -----------------------------------------------------
    # 7. SEND STK PUSH REQUEST
    # -----------------------------------------------------

    url = (
        f'{get_mpesa_base_url()}'
        '/mpesa/stkpush/v1/processrequest'
    )

    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }

    try:

        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=get_mpesa_timeout()
        )

    except requests.exceptions.ConnectTimeout:

        # A connection timeout means the connection was not
        # established. The request was not successfully sent.
        logger.exception(
            'Connection timeout before STK Push could be sent.'
        )

        raise ValueError(
            'Could not establish a connection to Safaricom. '
            'Please try again later.'
        )

    except requests.exceptions.ReadTimeout as error:

        # Safaricom may have received the request even though
        # Django did not receive its response.
        logger.exception(
            'STK Push response timed out. Payment requires reconciliation.'
        )

        raise MpesaPaymentUncertainError(
            'Safaricom may have received your payment request, '
            'but its response timed out. Do not initiate another payment '
            'until the current payment has been checked.'
        ) from error

    except requests.exceptions.RequestException as error:

        # Conservatively treat other network errors as uncertain.
        logger.exception(
            'Network error during STK Push. Manual reconciliation required.'
        )

        raise MpesaPaymentUncertainError(
            'A network error occurred while processing your M-Pesa request. '
            'Its status is uncertain. Please check before trying again.'
        ) from error

    # -----------------------------------------------------
    # 8. READ SAFARICOM RESPONSE
    # -----------------------------------------------------

    logger.info(
        'M-Pesa STK Push HTTP status: %s',
        response.status_code
    )

    try:

        result = response.json()

    except ValueError as error:

        logger.error(
            'Safaricom returned a non-JSON STK response. HTTP %s.',
            response.status_code
        )

        if response.status_code >= 500 or response.status_code == 200:

            raise MpesaPaymentUncertainError(
                'Safaricom returned an unexpected response. '
                'The payment status must be checked before another attempt.'
            ) from error

        raise ValueError(
            'Safaricom returned an invalid STK Push response.'
        ) from error

    if not isinstance(result, dict):

        raise MpesaPaymentUncertainError(
            'Safaricom returned an unexpected response. '
            'Please check the payment status before trying again.'
        )

    # -----------------------------------------------------
    # 9. HANDLE HTTP ERRORS
    # -----------------------------------------------------

    if not response.ok:

        logger.error(
            'Safaricom rejected STK Push. HTTP %s. Response: %s',
            response.status_code,
            result
        )

        # A server-side error can occur after the request
        # has reached Safaricom. Do not assume it failed.
        if response.status_code >= 500:

            raise MpesaPaymentUncertainError(
                'Safaricom experienced a server error while processing '
                'your request. Please check the payment status before '
                'trying again.'
            )

        error_message = (
            result.get('errorMessage')
            or result.get('ResponseDescription')
            or 'Safaricom rejected the STK Push request.'
        )

        raise ValueError(
            f'M-Pesa request rejected: {error_message}'
        )

    # -----------------------------------------------------
    # 10. CHECK SAFARICOM RESPONSE CODE
    # -----------------------------------------------------

    if str(result.get('ResponseCode')) != '0':

        error_message = result.get(
            'ResponseDescription',
            'Safaricom could not initiate the payment.'
        )

        logger.error(
            'STK Push was not accepted: %s',
            result
        )

        raise ValueError(error_message)

    # -----------------------------------------------------
    # 11. VERIFY CHECKOUT REQUEST ID
    # -----------------------------------------------------

    checkout_request_id = result.get(
        'CheckoutRequestID'
    )

    merchant_request_id = result.get(
        'MerchantRequestID'
    )

    if not checkout_request_id:

        logger.error(
            'Safaricom returned success without CheckoutRequestID.'
        )

        raise MpesaPaymentUncertainError(
            'Safaricom accepted the request but did not return '
            'a checkout request ID. Manual verification is required.'
        )

    # -----------------------------------------------------
    # 12. SAVE PAYMENT REQUEST DETAILS
    # -----------------------------------------------------

    payment.phone_number = phone_number

    payment.merchant_request_id = merchant_request_id

    payment.checkout_request_id = checkout_request_id

    payment.status = Payment.Status.PENDING

    payment.result_code = ''

    payment.result_description = result.get(
        'ResponseDescription',
        'STK Push sent successfully. Awaiting customer confirmation.'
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

    # -----------------------------------------------------
    # 13. UPDATE ORDER PAYMENT STATUS
    # -----------------------------------------------------

    order = payment.order

    order.payment_status = Order.PaymentStatus.PENDING

    order.save(
        update_fields=[
            'payment_status',
            'updated_at'
        ]
    )

    logger.info(
        'STK Push initiated. Payment ID: %s',
        payment.pk
    )

    return result


# =========================================================
# PAYMENT PAGE
# =========================================================

@login_required
def payment_page(request, order_id):
    """
    Securely handle payment for an individual customer order.

    Prevents duplicate active payment attempts.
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
    # 2. CHECK WHETHER ORDER IS ALREADY PAID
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
    # 3. CHECK FOR EXISTING ACTIVE PAYMENT
    # -----------------------------------------------------

    existing_active_payment = order.payments.filter(
        status__in=[
            Payment.Status.INITIATED,
            Payment.Status.PENDING
        ]
    ).order_by('-created_at').first()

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

    if request.method == 'POST' and form.is_valid():

        method = form.cleaned_data['method']

        phone_number = form.cleaned_data.get(
            'phone_number',
            ''
        )

        # -------------------------------------------------
        # 5. VALIDATE ORDER AMOUNT
        # -------------------------------------------------

        try:

            order_amount = Decimal(
                str(order.total_amount)
            )

        except (InvalidOperation, TypeError, ValueError):

            messages.error(
                request,
                'This order has an invalid payment amount.'
            )

            return redirect('orders:order_list')

        if not order_amount.is_finite() or order_amount <= 0:

            messages.error(
                request,
                'This order has an invalid payment amount.'
            )

            return redirect('orders:order_list')

        if (
            method == Payment.Method.MPESA
            and order_amount != order_amount.to_integral_value()
        ):

            messages.error(
                request,
                'M-Pesa requires a whole Kenyan shilling amount. '
                'Please contact support.'
            )

            return redirect('orders:order_list')

        # Validate the phone before creating a payment record.
        if method == Payment.Method.MPESA:

            try:

                phone_number = normalize_phone(phone_number)

            except ValueError as error:

                messages.error(request, str(error))

                return render(
                    request,
                    'payment_page.html',
                    {
                        'order': order,
                        'form': form,
                    }
                )

        # -------------------------------------------------
        # 6. CREATE PAYMENT RECORD
        # -------------------------------------------------

        with transaction.atomic():

            locked_order = Order.objects.select_for_update().get(
                pk=order.pk,
                customer=request.user
            )

            if (
                locked_order.payment_status
                == Order.PaymentStatus.PAID
            ):

                messages.info(
                    request,
                    'This order has already been paid.'
                )

                return redirect('orders:order_list')

            existing_active_payment = locked_order.payments.filter(
                status__in=[
                    Payment.Status.INITIATED,
                    Payment.Status.PENDING
                ]
            ).order_by('-created_at').first()

            if existing_active_payment:

                messages.info(
                    request,
                    'A payment request already exists for this order.'
                )

                return redirect(
                    'payments:success',
                    payment_reference=existing_active_payment.payment_reference
                )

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

            locked_order.payment_status = Order.PaymentStatus.PENDING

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
        # 8. INITIATE MPESA STK PUSH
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

        except MpesaPaymentUncertainError as error:

            logger.warning(
                'M-Pesa payment status is uncertain. Payment reference: %s',
                payment.payment_reference
            )

            with transaction.atomic():

                locked_order = Order.objects.select_for_update().get(
                    pk=payment.order_id
                )

                locked_payment = Payment.objects.select_for_update().get(
                    pk=payment.pk
                )

                if locked_payment.status != Payment.Status.SUCCESS:

                    locked_payment.status = Payment.Status.PENDING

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

            messages.warning(
                request,
                'Your M-Pesa request may have reached Safaricom, '
                'but confirmation is not yet available. '
                'Do not make another payment until this attempt is checked.'
            )

            return redirect(
                'payments:success',
                payment_reference=payment.payment_reference
            )

        except (requests.RequestException, ValueError) as error:

            logger.exception(
                'M-Pesa payment initiation failed. Reference: %s',
                payment.payment_reference
            )

            with transaction.atomic():

                locked_order = Order.objects.select_for_update().get(
                    pk=payment.order_id
                )

                locked_payment = Payment.objects.select_for_update().get(
                    pk=payment.pk
                )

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
                f'We could not initiate your M-Pesa payment: {error}'
            )

            return redirect(
                'payments:failed',
                payment_reference=payment.payment_reference
            )

        except Exception:

            logger.exception(
                'Unexpected M-Pesa payment error. Reference: %s',
                payment.payment_reference
            )

            # Unexpected errors after payment initiation are
            # treated conservatively. Do not assume Safaricom
            # did not receive the request.
            with transaction.atomic():

                locked_order = Order.objects.select_for_update().get(
                    pk=payment.order_id
                )

                locked_payment = Payment.objects.select_for_update().get(
                    pk=payment.pk
                )

                if locked_payment.status != Payment.Status.SUCCESS:

                    locked_payment.status = Payment.Status.PENDING

                    locked_payment.result_description = (
                        'An unexpected error occurred during payment '
                        'processing. Manual verification is required.'
                    )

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

            messages.warning(
                request,
                'We could not confirm the payment request. '
                'Please contact support before trying again.'
            )

            return redirect(
                'payments:success',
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
    Receive Safaricom Daraja STK Push callbacks.

    IMPORTANT:
    Callback data is checked against the payment record.
    For production, also implement server-to-server STK Query
    reconciliation and appropriate callback verification controls.
    """

    try:

        callback = json.loads(
            request.body.decode('utf-8')
        )

        if not isinstance(callback, dict):
            raise ValueError('Invalid callback structure.')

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

        if not checkout_request_id or result_code is None:

            logger.warning(
                'M-Pesa callback is missing required fields.'
            )

            return JsonResponse(
                {
                    'ResultCode': 1,
                    'ResultDesc': 'Missing callback information'
                },
                status=400
            )

        # -------------------------------------------------
        # 1. FIND PAYMENT
        # -------------------------------------------------

        payment_id = Payment.objects.filter(
            checkout_request_id=checkout_request_id
        ).values_list(
            'pk',
            flat=True
        ).first()

        if not payment_id:

            logger.warning(
                'Unknown M-Pesa checkout request received.'
            )

            # Acknowledge unknown callbacks to avoid unnecessary
            # repeated delivery. Investigate them in server logs.
            return JsonResponse(
                {
                    'ResultCode': 0,
                    'ResultDesc': 'Accepted'
                }
            )

        # -------------------------------------------------
        # 2. LOCK ORDER AND PAYMENT
        # -------------------------------------------------

        with transaction.atomic():

            initial_payment = Payment.objects.only(
                'order_id'
            ).get(
                pk=payment_id
            )

            order = Order.objects.select_for_update().get(
                pk=initial_payment.order_id
            )

            payment = Payment.objects.select_for_update().get(
                pk=payment_id
            )

            # -------------------------------------------------
            # 3. HANDLE DUPLICATE CALLBACKS
            # -------------------------------------------------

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
            # 4. SUCCESSFUL PAYMENT
            # -------------------------------------------------

            if str(result_code) == '0':

                callback_metadata = (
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
                    for item in callback_metadata
                    if isinstance(item, dict) and item.get('Name')
                }

                receipt = metadata.get(
                    'MpesaReceiptNumber'
                )

                callback_amount = metadata.get(
                    'Amount'
                )

                callback_phone = metadata.get(
                    'PhoneNumber'
                )

                # Validate transaction amount.
                try:

                    received_amount = Decimal(
                        str(callback_amount)
                    )

                    expected_amount = Decimal(
                        str(payment.amount)
                    )

                    valid_amount = (
                        received_amount == expected_amount
                    )

                except (
                    InvalidOperation,
                    TypeError,
                    ValueError
                ):

                    valid_amount = False

                # Validate customer phone.
                valid_phone = False

                if callback_phone is not None:

                    try:

                        valid_phone = (
                            normalize_phone(callback_phone)
                            == normalize_phone(payment.phone_number)
                        )

                    except ValueError:

                        valid_phone = False

                # -------------------------------------------------
                # 5. VERIFY CALLBACK DETAILS
                # -------------------------------------------------

                if (
                    not receipt
                    or not valid_amount
                    or not valid_phone
                ):

                    payment.status = Payment.Status.PENDING

                    payment.result_description = (
                        'Safaricom reported a successful transaction, '
                        'but the receipt, amount or phone details '
                        'require further verification.'
                    )

                    payment.save()

                    logger.warning(
                        'M-Pesa callback requires manual verification. '
                        'Payment reference: %s',
                        payment.payment_reference
                    )

                    return JsonResponse(
                        {
                            'ResultCode': 0,
                            'ResultDesc': 'Accepted for verification'
                        }
                    )

                # -------------------------------------------------
                # 6. PREVENT DUPLICATE RECEIPTS
                # -------------------------------------------------

                duplicate_receipt = Payment.objects.filter(
                    mpesa_receipt_number=receipt
                ).exclude(
                    pk=payment.pk
                ).exists()

                if duplicate_receipt:

                    logger.critical(
                        'Duplicate M-Pesa receipt detected.'
                    )

                    payment.status = Payment.Status.PENDING

                    payment.result_description = (
                        'A duplicate M-Pesa receipt was detected. '
                        'Manual verification is required.'
                    )

                    payment.save()

                    return JsonResponse(
                        {
                            'ResultCode': 0,
                            'ResultDesc': 'Accepted for verification'
                        }
                    )

                # -------------------------------------------------
                # 7. MARK PAYMENT SUCCESSFUL
                # -------------------------------------------------

                payment.status = Payment.Status.SUCCESS

                payment.mpesa_receipt_number = receipt

                payment.paid_at = timezone.now()

                payment.result_description = (
                    'M-Pesa payment completed successfully.'
                )

                payment.save()

                # Update the order.
                order.payment_status = Order.PaymentStatus.PAID

                order.save(
                    update_fields=[
                        'payment_status',
                        'updated_at'
                    ]
                )

                # Check for other successful payments on this order.
                other_successful_payments = order.payments.filter(
                    status=Payment.Status.SUCCESS
                ).exclude(
                    pk=payment.pk
                ).exists()

                if other_successful_payments:

                    logger.critical(
                        'Multiple successful payments detected for order %s.',
                        order.order_number
                    )

                logger.info(
                    'M-Pesa payment successfully confirmed. '
                    'Payment reference: %s',
                    payment.payment_reference
                )

            # -------------------------------------------------
            # 8. FAILED OR CANCELLED PAYMENT
            # -------------------------------------------------

            else:

                payment.status = Payment.Status.FAILED

                payment.save()

                refresh_order_payment_status(
                    order
                )

                logger.warning(
                    'M-Pesa payment failed. Reference: %s, Result code: %s',
                    payment.payment_reference,
                    result_code
                )

        return JsonResponse(
            {
                'ResultCode': 0,
                'ResultDesc': 'Accepted'
            }
        )

    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):

        logger.exception(
            'Invalid data received at M-Pesa callback endpoint.'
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
    """
    Display payment history for the currently logged-in customer.
    """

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
        status__in=[
            Payment.Status.FAILED,
            Payment.Status.CANCELLED
        ]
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
