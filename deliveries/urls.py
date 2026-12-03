
from django.urls import path

from . import views


app_name = 'deliveries'


urlpatterns = [

    # Delivery dashboard
    path(
        'dashboard/',
        views.delivery_dashboard,
        name='dashboard'
    ),

    # Deliveries assigned to the logged-in rider
    path(
        'assigned/',
        views.assigned_deliveries,
        name='assigned_deliveries'
    ),

    # Individual delivery details
    path(
        '<int:pk>/',
        views.delivery_detail,
        name='delivery_detail'
    ),

    # Assign a rider to a delivery
    path(
        '<int:pk>/assign/',
        views.assign_delivery,
        name='assign_delivery'
    ),

    # Update delivery progress
    path(
        '<int:pk>/update-status/',
        views.update_delivery_status,
        name='update_delivery_status'
    ),

    # Customer delivery tracking
    path(
        'track/<uuid:tracking_number>/',
        views.delivery_tracking,
        name='delivery_tracking'
    ),

]
