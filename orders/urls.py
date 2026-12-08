
from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [

    # ==========================================
    # SHOPPING CART
    # ==========================================

    path(
        'cart/',
        views.cart_view,
        name='cart'
    ),

    path(
        'cart/add/<int:product_id>/',
        views.add_to_cart,
        name='add_to_cart'
    ),

    path(
        'cart/update/<int:product_id>/',
        views.update_cart,
        name='update_cart'
    ),

    path(
        'cart/remove/<int:product_id>/',
        views.remove_from_cart,
        name='remove_from_cart'
    ),

    # ==========================================
    # CHECKOUT AND ORDER SUCCESS
    # ==========================================

    path(
        'checkout/',
        views.checkout,
        name='checkout'
    ),

    path(
        'success/',
        views.order_success,
        name='success'
    ),

    # ==========================================
    # CUSTOMER ORDERS
    # ==========================================

    path(
        'my-orders/',
        views.order_list,
        name='order_list'
    ),

    # Sidebar-compatible name for customer order history.
    path(
        'my-orders/',
        views.order_list,
        name='history'
    ),

    path(
        '<int:pk>/',
        views.order_detail,
        name='order_detail'
    ),

    # ==========================================
    # VENDOR ORDER MANAGEMENT
    # ==========================================

    path(
        'vendor/orders/',
        views.vendor_order_list,
        name='vendor_order_list'
    ),

    path(
        'vendor/orders/<int:pk>/',
        views.vendor_order_detail,
        name='vendor_order_detail'
    ),

]
