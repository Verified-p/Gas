
from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from products.models import Product
from vendors.models import Vendor

from .forms import CheckoutForm
from .models import Order, OrderItem

CART_SESSION_ID = 'gaslink_cart'

def get_cart(request):
    return request.session.get(CART_SESSION_ID, {})

def get_cart_products(cart):
    product_ids = [int(product_id) for product_id in cart.keys()]

    products = Product.objects.filter(
        id__in=product_ids,
        is_available=True,
        stock_quantity__gt=0,
        vendor__status=Vendor.Status.APPROVED
    ).select_related('vendor', 'category')

    product_map = {product.id: product for product in products}

    cart_items = []
    vendor_groups = defaultdict(list)
    subtotal = Decimal('0.00')

    for product_id, quantity in cart.items():
        product = product_map.get(int(product_id))

        if not product:
            continue

        quantity = int(quantity)

        if quantity < 1:
            continue

        line_total = product.price * quantity

        item = {
            'product': product,
            'quantity': quantity,
            'line_total': line_total,
        }

        cart_items.append(item)
        vendor_groups[product.vendor].append(item)
        subtotal += line_total

    return cart_items, vendor_groups, subtotal

def cart_view(request):
    cart = get_cart(request)
    cart_items, vendor_groups, subtotal = get_cart_products(cart)

    # Remove products that are no longer available.
    valid_ids = {str(item['product'].id) for item in cart_items}

    if set(cart.keys()) != valid_ids:
        cart = {
            key: value for key, value in cart.items()
            if key in valid_ids
        }
        request.session[CART_SESSION_ID] = cart
        request.session.modified = True

    context = {
        'cart_items': cart_items,
        'vendor_groups': dict(vendor_groups),
        'subtotal': subtotal,
        'cart_count': sum(item['quantity'] for item in cart_items),
    }

    return render(request, 'orders/cart.html', context)

@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('vendor'),
        pk=product_id,
        is_available=True,
        vendor__status=Vendor.Status.APPROVED
    )

    if product.stock_quantity < 1:
        messages.error(request, 'This product is currently out of stock.')
        return redirect('products:detail', pk=product.pk)

    cart = request.session.get(CART_SESSION_ID, {})
    product_key = str(product.id)

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        quantity = 1

    current_quantity = int(cart.get(product_key, 0))
    new_quantity = current_quantity + quantity

    if new_quantity > product.stock_quantity:
        messages.error(
            request,
            f'Only {product.stock_quantity} units are currently available.'
        )
        return redirect('orders:cart')

    cart[product_key] = new_quantity
    request.session[CART_SESSION_ID] = cart
    request.session.modified = True

    messages.success(request, f'{product.name} added to your cart.')

    return redirect('orders:cart')

@require_POST
def update_cart(request, product_id):
    cart = get_cart(request)
    product_key = str(product_id)

    if product_key not in cart:
        messages.error(request, 'This product is not in your cart.')
        return redirect('orders:cart')

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        messages.error(request, 'Enter a valid quantity.')
        return redirect('orders:cart')

    product = get_object_or_404(
        Product,
        pk=product_id,
        is_available=True,
        vendor__status=Vendor.Status.APPROVED
    )

    if quantity < 1:
        messages.error(request, 'Quantity must be at least 1.')
    elif quantity > product.stock_quantity:
        messages.error(
            request,
            f'Only {product.stock_quantity} units are available.'
        )
    else:
        cart[product_key] = quantity
        request.session[CART_SESSION_ID] = cart
        request.session.modified = True
        messages.success(request, 'Cart updated successfully.')

    return redirect('orders:cart')

@require_POST
def remove_from_cart(request, product_id):
    cart = get_cart(request)
    product_key = str(product_id)

    if product_key in cart:
        del cart[product_key]
        request.session[CART_SESSION_ID] = cart
        request.session.modified = True
        messages.success(request, 'Product removed from your cart.')

    return redirect('orders:cart')

@login_required
def checkout(request):
    cart = get_cart(request)

    if not cart:
        messages.warning(request, 'Your shopping cart is empty.')
        return redirect('orders:cart')

    cart_items, vendor_groups, subtotal = get_cart_products(cart)

    if not cart_items:
        request.session[CART_SESSION_ID] = {}
        messages.error(
            request,
            'Your cart contains no currently available products.'
        )
        return redirect('orders:cart')

    initial_data = {
        'recipient_name': request.user.get_full_name() or request.user.username,
        'delivery_phone': getattr(request.user, 'phone_number', ''),
        'delivery_town': getattr(request.user, 'city', '') or 'Kisii',
    }

    if request.method == 'POST':
        form = CheckoutForm(request.POST)

        if form.is_valid():
            created_orders = []

            try:
                with transaction.atomic():

                    # Lock and re-check every product before creating orders.
                    product_ids = sorted(
                        int(product_id) for product_id in cart.keys()
                    )

                    locked_products = Product.objects.select_for_update().filter(
                        id__in=product_ids
                    ).select_related('vendor')

                    locked_map = {
                        product.id: product for product in locked_products
                    }

                    # Validate the entire cart before making any changes.
                    for product_id, quantity in cart.items():
                        product = locked_map.get(int(product_id))

                        if not product:
                            raise ValidationError(
                                'One or more products no longer exist.'
                            )

                        if (
                            not product.is_available
                            or product.vendor.status != Vendor.Status.APPROVED
                        ):
                            raise ValidationError(
                                f'{product.name} is no longer available.'
                            )

                        if (
                            int(quantity) < 1
                            or int(quantity) > product.stock_quantity
                        ):
                            raise ValidationError(
                                f'Insufficient stock for {product.name}. '
                                f'Available quantity: {product.stock_quantity}.'
                            )

                    # Group products according to their vendors.
                    grouped_items = defaultdict(list)

                    for product_id, quantity in cart.items():
                        product = locked_map[int(product_id)]

                        grouped_items[product.vendor_id].append(
                            (product, int(quantity))
                        )

                    # Create one order for each vendor.
                    for vendor_id, items in grouped_items.items():

                        vendor = items[0][0].vendor

                        order_subtotal = sum(
                            (
                                product.price * quantity
                                for product, quantity in items
                            ),
                            Decimal('0.00')
                        )

                        delivery_fee = Decimal('0.00')

                        order = Order.objects.create(
                            customer=request.user,
                            vendor=vendor,
                            recipient_name=form.cleaned_data['recipient_name'],
                            delivery_phone=form.cleaned_data['delivery_phone'],
                            delivery_address=form.cleaned_data['delivery_address'],
                            delivery_town=form.cleaned_data['delivery_town'],
                            delivery_notes=form.cleaned_data['delivery_notes'],
                            subtotal=order_subtotal,
                            delivery_fee=delivery_fee,
                            total_amount=order_subtotal + delivery_fee,
                        )

                        # Create order items and update stock.
                        for product, quantity in items:

                            OrderItem.objects.create(
                                order=order,
                                product=product,
                                product_name=product.name,
                                unit_price=product.price,
                                quantity=quantity,
                                line_total=product.price * quantity,
                            )

                            product.stock_quantity -= quantity

                            if product.stock_quantity == 0:
                                product.is_available = False

                            product.save(
                                update_fields=[
                                    'stock_quantity',
                                    'is_available',
                                    'updated_at'
                                ]
                            )

                        created_orders.append(order)

                # Clear the cart only after successful order creation.
                request.session[CART_SESSION_ID] = {}

                request.session['gaslink_success_order_ids'] = [
                    order.id for order in created_orders
                ]

                request.session.modified = True

                messages.success(
                    request,
                    'Your order has been created successfully. '
                    'Please complete your payment.'
                )

                # One vendor: proceed directly to payment.
                if len(created_orders) == 1:
                    return redirect(
                        'payments:pay',
                        order_id=created_orders[0].id
                    )

                # Multiple vendors: show all orders separately.
                return redirect('orders:success')

            except ValidationError as error:
                messages.error(request, ' '.join(error.messages))

    else:
        form = CheckoutForm(initial=initial_data)

    context = {
        'form': form,
        'cart_items': cart_items,
        'vendor_groups': dict(vendor_groups),
        'subtotal': subtotal,
        'vendor_count': len(vendor_groups),
        'order_count': len(vendor_groups),
    }

    return render(request, 'checkout.html', context)

@login_required
def order_success(request):
    """
    Display the orders created during the customer's latest checkout.

    Each order must belong to the currently authenticated customer.
    Multiple vendor orders are displayed in their original creation order.
    """

    order_ids = request.session.get('gaslink_success_order_ids', [])

    # Ensure the session contains a valid list of order IDs.
    if not isinstance(order_ids, (list, tuple)) or not order_ids:
        messages.info(
            request,
            'No recent order confirmation was found. '
            'You can view your previous orders below.'
        )
        return redirect('orders:order_list')

    # Retrieve only orders belonging to the logged-in customer.
    retrieved_orders = Order.objects.filter(
        id__in=order_ids,
        customer=request.user
    ).select_related(
        'vendor',
        'customer'
    ).prefetch_related(
        'items'
    )

    # Preserve the order in which the orders were created.
    orders_by_id = {
        order.id: order for order in retrieved_orders
    }

    orders = [
        orders_by_id[order_id]
        for order_id in order_ids
        if order_id in orders_by_id
    ]

    if not orders:
        messages.info(
            request,
            'Your recent orders could not be found. '
            'Please check your order history.'
        )
        return redirect('orders:order_list')

    context = {
        'orders': orders,
        'order_count': len(orders),
    }

    return render(
        request,
        'order_success.html',
        context
    )


@login_required
def order_list(request):
    orders = Order.objects.filter(
        customer=request.user
    ).select_related('vendor').prefetch_related('items')

    return render(request, 'order_list.html', {
        'orders': orders,
    })

@login_required
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.select_related('vendor', 'customer').prefetch_related('items'),
        pk=pk,
        customer=request.user
    )

    return render(request, 'order_detail.html', {
        'order': order,
    })

@login_required
def vendor_order_list(request):
    try:
        vendor = request.user.vendor
    except Vendor.DoesNotExist:
        raise Http404('Vendor profile not found.')

    if vendor.status != Vendor.Status.APPROVED:
        raise Http404('Vendor account is not approved.')

    orders = Order.objects.filter(
        vendor=vendor
    ).select_related('customer').prefetch_related('items')

    return render(request, 'order_list.html', {
        'orders': orders,
        'vendor_view': True,
    })

@login_required
def vendor_order_detail(request, pk):
    try:
        vendor = request.user.vendor
    except Vendor.DoesNotExist:
        raise Http404('Vendor profile not found.')

    if vendor.status != Vendor.Status.APPROVED:
        raise Http404('Vendor account is not approved.')

    order = get_object_or_404(
        Order.objects.select_related('vendor', 'customer').prefetch_related('items'),
        pk=pk,
        vendor=vendor
    )

    return render(request, 'order_detail.html', {
        'order': order,
        'vendor_view': True,
    })