
from django.shortcuts import render
from products.models import Product


def home(request):
    featured_products = Product.objects.filter(
        is_available=True,
        stock_quantity__gt=0
    ).select_related(
        'vendor',
        'category'
    ).order_by('-created_at')[:8]

    return render(request, 'home.html', {
        'featured_products': featured_products,
    })
 