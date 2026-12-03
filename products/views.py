
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q

from vendors.models import Vendor
from .models import Product, ProductCategory
from .forms import ProductForm


def get_approved_vendor(user):
    """
    Return the logged-in user's approved vendor business.
    """

    try:
        vendor = user.vendor
    except Vendor.DoesNotExist:
        raise PermissionDenied(
            'You do not have a registered vendor account.'
        )

    if vendor.status != Vendor.Status.APPROVED:
        raise PermissionDenied(
            'Your vendor account has not been approved.'
        )

    return vendor


def product_list(request):

    products = Product.objects.filter(
        vendor__status=Vendor.Status.APPROVED,
        is_available=True,
        stock_quantity__gt=0
    ).select_related('vendor', 'category')

    search_query = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '').strip()
    product_type = request.GET.get('type', '').strip()

    if search_query:
        products = products.filter(
            Q(name__icontains=search_query) |
            Q(brand__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(vendor__business_name__icontains=search_query)
        )

    if category_id:
        products = products.filter(
            category_id=category_id
        )

    valid_types = Product.ProductType.values

    if product_type in valid_types:
        products = products.filter(
            product_type=product_type
        )

    categories = ProductCategory.objects.all()

    return render(request, 'products/product_list.html', {
        'products': products,
        'categories': categories,
        'search_query': search_query,
        'selected_category': category_id,
        'selected_type': product_type,
        'product_types': Product.ProductType.choices,
    })


def product_detail(request, pk):

    product = get_object_or_404(
        Product.objects.select_related('vendor', 'category'),
        pk=pk,
        vendor__status=Vendor.Status.APPROVED
    )

    return render(request, 'products/product_detail.html', {
        'product': product
    })


@login_required
def product_create(request):

    vendor = get_approved_vendor(request.user)

    if request.method == 'POST':
        form = ProductForm(
            request.POST,
            request.FILES
        )

        if form.is_valid():
            product = form.save(commit=False)
            product.vendor = vendor
            product.save()

            messages.success(
                request,
                'Your product has been added successfully.'
            )

            return redirect(
                'products:detail',
                pk=product.pk
            )

    else:
        form = ProductForm()

    return render(request, 'products/product_create.html', {
        'form': form
    })


@login_required
def product_edit(request, pk):

    vendor = get_approved_vendor(request.user)

    product = get_object_or_404(
        Product,
        pk=pk,
        vendor=vendor
    )

    if request.method == 'POST':
        form = ProductForm(
            request.POST,
            request.FILES,
            instance=product
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Product updated successfully.'
            )

            return redirect(
                'products:detail',
                pk=product.pk
            )

    else:
        form = ProductForm(instance=product)

    return render(request, 'products/product_edit.html', {
        'form': form,
        'product': product
    })


def categories_view(request):

    categories = ProductCategory.objects.all()

    return render(request, 'products/categories.html', {
        'categories': categories
    })
