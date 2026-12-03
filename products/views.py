
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Count

from vendors.models import Vendor
from .models import Product, ProductCategory
from .forms import ProductForm


# --------------------------------------------------
# APPROVED VENDOR CHECK
# --------------------------------------------------

def get_approved_vendor(user):
    try:
        vendor = user.vendor
    except Vendor.DoesNotExist:
        raise PermissionDenied(
            "You must register as a vendor before managing products."
        )

    if vendor.status != Vendor.Status.APPROVED:
        raise PermissionDenied(
            "Your vendor account must be approved before managing products."
        )

    return vendor


# --------------------------------------------------
# PRODUCT LIST
# --------------------------------------------------

def product_list(request):
    products = Product.objects.filter(
        is_available=True,
        stock_quantity__gt=0,
        vendor__status=Vendor.Status.APPROVED
    ).select_related(
        'vendor',
        'category'
    )

    search_query = request.GET.get('search', '').strip()
    category_id = request.GET.get('category', '').strip()

    if search_query:
        products = products.filter(
            Q(name__icontains=search_query) |
            Q(brand__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(vendor__business_name__icontains=search_query)
        )

    if category_id:
        products = products.filter(category_id=category_id)

    categories = ProductCategory.objects.all()

    context = {
        'products': products,
        'categories': categories,
        'search_query': search_query,
        'selected_category': category_id,
    }

    return render(request, 'product_list.html', context)


# --------------------------------------------------
# PRODUCT DETAILS
# --------------------------------------------------

def product_detail(request, pk):
    product = get_object_or_404(
        Product.objects.select_related('vendor', 'category'),
        pk=pk,
        is_available=True,
        stock_quantity__gt=0,
        vendor__status=Vendor.Status.APPROVED
    )

    related_products = Product.objects.filter(
        category=product.category,
        is_available=True,
        stock_quantity__gt=0,
        vendor__status=Vendor.Status.APPROVED
    ).exclude(
        pk=product.pk
    )[:4]

    context = {
        'product': product,
        'related_products': related_products,
    }

    return render(request, 'product_detail.html', context)


# --------------------------------------------------
# CREATE PRODUCT
# --------------------------------------------------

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
                'Product added successfully!'
            )

            return redirect(
                'products:detail',
                pk=product.pk
            )
    else:
        form = ProductForm()

    return render(
        request,
        'product_create.html',
        {'form': form}
    )


# --------------------------------------------------
# EDIT PRODUCT
# --------------------------------------------------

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
                'Product updated successfully!'
            )

            return redirect(
                'products:detail',
                pk=product.pk
            )
    else:
        form = ProductForm(instance=product)

    context = {
        'form': form,
        'product': product,
    }

    return render(
        request,
        'product_edit.html',
        context
    )


# --------------------------------------------------
# PRODUCT CATEGORIES
# --------------------------------------------------

def categories_view(request):
    categories = ProductCategory.objects.annotate(
        product_count=Count(
            'products',
            filter=Q(
                products__is_available=True,
                products__stock_quantity__gt=0,
                products__vendor__status=Vendor.Status.APPROVED
            ),
            distinct=True
        )
    )

    return render(
        request,
        'categories.html',
        {'categories': categories}
    )
