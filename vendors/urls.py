
from django.urls import path
from . import views

app_name = 'vendors'

urlpatterns = [
    path('', views.vendor_list, name='list'),

    path('register/', views.vendor_register, name='register'),

    path('profile/', views.vendor_profile, name='profile'),

    path('dashboard/', views.vendor_dashboard, name='dashboard'),

    path('orders/', views.vendor_orders, name='orders'),
]
