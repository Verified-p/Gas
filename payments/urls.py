
from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [

    # Customer payment page
    path(
        'order/<int:order_id>/',
        views.payment_page,
        name='pay'
    ),

    # Payment results
    path(
        'success/<uuid:payment_reference>/',
        views.payment_success,
        name='success'
    ),

    path(
        'failed/<uuid:payment_reference>/',
        views.payment_failed,
        name='failed'
    ),

    # Customer payment history
    path(
        'history/',
        views.payment_history,
        name='history'
    ),

    # Safaricom Daraja callback
    path(
        'mpesa/callback/',
        views.mpesa_callback,
        name='mpesa_callback'
    ),

]

