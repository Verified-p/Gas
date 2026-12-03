
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404

from .models import Vendor
from .forms import VendorRegistrationForm


def approved_vendor_required(view_func):

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        try:
            vendor = request.user.vendor
        except Vendor.DoesNotExist:
            messages.warning(
                request,
                'You need to register your business first.'
            )
            return redirect('vendors:register')

        if vendor.status != Vendor.Status.APPROVED:
            messages.warning(
                request,
                'Your vendor account has not yet been approved.'
            )
            return redirect('vendors:profile')

        return view_func(request, *args, **kwargs)

    return wrapper


@login_required
def vendor_register(request):

    if hasattr(request.user, 'vendor'):
        messages.info(
            request,
            'You have already submitted a vendor application.'
        )
        return redirect('vendors:profile')

    if request.user.role in ['RIDER', 'ADMIN']:
        messages.error(
            request,
            'This account cannot submit a vendor application.'
        )
        return redirect('accounts:profile')

    if request.method == 'POST':
        form = VendorRegistrationForm(request.POST)

        if form.is_valid():
            vendor = form.save(commit=False)
            vendor.owner = request.user
            vendor.status = Vendor.Status.PENDING
            vendor.save()

            messages.success(
                request,
                'Your vendor application has been submitted successfully. '
                'Please wait for administrator approval.'
            )

            return redirect('vendors:profile')

    else:
        form = VendorRegistrationForm(initial={
            'email': request.user.email,
            'phone_number': request.user.phone_number,
            'town': request.user.city or 'Kisii',
        })

    return render(request, 'vendor_register.html', {
        'form': form
    })


@login_required
def vendor_profile(request):

    try:
        vendor = request.user.vendor
    except Vendor.DoesNotExist:
        messages.info(
            request,
            'You have not registered your business yet.'
        )
        return redirect('vendors:register')

    return render(request, 'vendor_profile.html', {
        'vendor': vendor
    })


@approved_vendor_required
def vendor_dashboard(request):

    vendor = request.user.vendor

    return render(request, 'vendor_dashboard.html', {
        'vendor': vendor,
    })


def vendor_list(request):

    vendors = Vendor.objects.filter(
        status=Vendor.Status.APPROVED
    )

    return render(request, 'vendor_list.html', {
        'vendors': vendors
    })


@approved_vendor_required
def vendor_orders(request):

    vendor = request.user.vendor

    # Orders will be connected when we build the orders app.
    orders = []

    return render(request, 'vendor_orders.html', {
        'vendor': vendor,
        'orders': orders,
    })
