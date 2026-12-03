
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from orders.models import Order
from .models import Delivery
from .forms import DeliveryAssignmentForm, DeliveryStatusUpdateForm


# --------------------------------------------------
# ACCESS CONTROL
# --------------------------------------------------

def is_admin(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.role == User.Role.ADMIN
        )
    )


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied(
                'Only administrators can access this page.'
            )

        return view_func(request, *args, **kwargs)

    return wrapper


def rider_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.role != User.Role.RIDER:
            raise PermissionDenied(
                'Only registered riders can access this page.'
            )

        return view_func(request, *args, **kwargs)

    return wrapper


# --------------------------------------------------
# DELIVERY DASHBOARD
# --------------------------------------------------

@login_required
def delivery_dashboard(request):

    user = request.user

    # Administrator dashboard
    if is_admin(user):

        deliveries = Delivery.objects.select_related(
            'order',
            'order__customer',
            'order__vendor',
            'rider'
        )

        context = {
            'total_deliveries': deliveries.count(),

            'pending_deliveries': deliveries.filter(
                status=Delivery.Status.PENDING
            ).count(),

            'assigned_deliveries': deliveries.filter(
                status=Delivery.Status.ASSIGNED
            ).count(),

            'in_transit_deliveries': deliveries.filter(
                status__in=[
                    Delivery.Status.PICKED_UP,
                    Delivery.Status.IN_TRANSIT,
                ]
            ).count(),

            'completed_deliveries': deliveries.filter(
                status=Delivery.Status.DELIVERED
            ).count(),

            'failed_deliveries': deliveries.filter(
                status=Delivery.Status.FAILED
            ).count(),

            'recent_deliveries': deliveries[:10],

            'available_riders': User.objects.filter(
                role=User.Role.RIDER,
                is_active=True
            ).count(),

            'delivery_statuses': Delivery.objects.values(
                'status'
            ).annotate(
                total=Count('id')
            ).order_by('status'),
        }

        return render(
            request,
            'delivery_dashboard.html',
            context
        )

    # Rider dashboard
    if user.role == User.Role.RIDER:

        deliveries = Delivery.objects.filter(
            rider=user
        ).select_related(
            'order',
            'order__customer',
            'order__vendor'
        )

        context = {
            'total_deliveries': deliveries.count(),

            'pending_deliveries': deliveries.filter(
                status=Delivery.Status.ASSIGNED
            ).count(),

            'in_transit_deliveries': deliveries.filter(
                status__in=[
                    Delivery.Status.PICKED_UP,
                    Delivery.Status.IN_TRANSIT,
                ]
            ).count(),

            'completed_deliveries': deliveries.filter(
                status=Delivery.Status.DELIVERED
            ).count(),

            'failed_deliveries': deliveries.filter(
                status=Delivery.Status.FAILED
            ).count(),

            'recent_deliveries': deliveries[:10],
        }

        return render(
            request,
            'delivery_dashboard.html',
            context
        )

    raise PermissionDenied(
        'You do not have permission to access the delivery dashboard.'
    )


# --------------------------------------------------
# RIDER ASSIGNED DELIVERIES
# --------------------------------------------------

@rider_required
def assigned_deliveries(request):

    deliveries = Delivery.objects.filter(
        rider=request.user
    ).select_related(
        'order',
        'order__customer',
        'order__vendor'
    )

    status_filter = request.GET.get('status', '').strip()

    if status_filter in Delivery.Status.values:
        deliveries = deliveries.filter(
            status=status_filter
        )

    search_query = request.GET.get('q', '').strip()

    if search_query:
        deliveries = deliveries.filter(
            Q(recipient_name__icontains=search_query)
            | Q(delivery_phone__icontains=search_query)
            | Q(delivery_address__icontains=search_query)
            | Q(delivery_town__icontains=search_query)
            | Q(tracking_number__icontains=search_query)
        )

    context = {
        'deliveries': deliveries,
        'status_filter': status_filter,
        'search_query': search_query,
    }

    return render(
        request,
        'assigned_deliveries.html',
        context
    )


# --------------------------------------------------
# DELIVERY DETAIL
# --------------------------------------------------

@login_required
def delivery_detail(request, pk):

    delivery = get_object_or_404(
        Delivery.objects.select_related(
            'order',
            'order__customer',
            'order__vendor',
            'rider'
        ).prefetch_related('order__items'),
        pk=pk
    )

    user = request.user

    # Check who is allowed to view this delivery.
    is_customer = delivery.order.customer_id == user.id

    is_rider = delivery.rider_id == user.id

    is_vendor = delivery.order.vendor.owner_id == user.id

    if not (
        is_admin(user)
        or is_customer
        or is_rider
        or is_vendor
    ):
        raise PermissionDenied(
            'You are not allowed to view this delivery.'
        )

    assignment_form = None
    status_form = None

    # Handle administrator rider assignment.
    if is_admin(user):

        assignment_form = DeliveryAssignmentForm(
            instance=delivery
        )

        if request.method == 'POST' and request.POST.get('action') == 'assign_rider':

            assignment_form = DeliveryAssignmentForm(
                request.POST,
                instance=delivery
            )

            if assignment_form.is_valid():

                if delivery.status in [
                    Delivery.Status.DELIVERED,
                    Delivery.Status.FAILED,
                    Delivery.Status.CANCELLED,
                ]:
                    messages.error(
                        request,
                        'A completed, failed or cancelled delivery cannot be reassigned.'
                    )

                elif not assignment_form.cleaned_data.get('rider'):
                    messages.error(
                        request,
                        'Please select a rider.'
                    )

                else:
                    delivery.rider = assignment_form.cleaned_data['rider']
                    delivery.status = Delivery.Status.ASSIGNED
                    delivery.assigned_at = timezone.now()

                    delivery.save()

                    messages.success(
                        request,
                        'Delivery successfully assigned to the rider.'
                    )

                    return redirect(
                        'deliveries:delivery_detail',
                        pk=delivery.pk
                    )

    # Handle rider delivery status updates.
    if is_rider:

        status_form = DeliveryStatusUpdateForm(
            instance=delivery
        )

        if request.method == 'POST' and request.POST.get('action') == 'update_status':

            status_form = DeliveryStatusUpdateForm(
                request.POST,
                instance=delivery
            )

            if status_form.is_valid():

                new_status = status_form.cleaned_data['status']

                allowed_transitions = {
                    Delivery.Status.ASSIGNED: [
                        Delivery.Status.PICKED_UP,
                    ],

                    Delivery.Status.PICKED_UP: [
                        Delivery.Status.IN_TRANSIT,
                        Delivery.Status.FAILED,
                    ],

                    Delivery.Status.IN_TRANSIT: [
                        Delivery.Status.DELIVERED,
                        Delivery.Status.FAILED,
                    ],
                }

                allowed_statuses = allowed_transitions.get(
                    delivery.status,
                    []
                )

                if new_status not in allowed_statuses:

                    messages.error(
                        request,
                        'This delivery status change is not allowed.'
                    )

                else:

                    delivery.status = new_status

                    if new_status == Delivery.Status.PICKED_UP:
                        delivery.picked_up_at = timezone.now()

                    elif new_status == Delivery.Status.DELIVERED:
                        delivery.delivered_at = timezone.now()

                        # Mark the associated order as completed.
                        order = delivery.order
                        order.status = Order.Status.COMPLETED
                        order.save(update_fields=['status', 'updated_at'])

                    elif new_status == Delivery.Status.FAILED:
                        delivery.failure_reason = (
                            status_form.cleaned_data['failure_reason']
                        )

                    delivery.save()

                    messages.success(
                        request,
                        'Delivery status successfully updated.'
                    )

                    return redirect(
                        'deliveries:delivery_detail',
                        pk=delivery.pk
                    )

    context = {
        'delivery': delivery,
        'assignment_form': assignment_form,
        'status_form': status_form,
        'is_admin': is_admin(user),
        'is_rider': is_rider,
    }

    return render(
        request,
        'delivery_detail.html',
        context
    )


# --------------------------------------------------
# CUSTOMER DELIVERY TRACKING
# --------------------------------------------------

@login_required
def delivery_tracking(request, tracking_number):

    delivery = get_object_or_404(
        Delivery.objects.select_related(
            'order',
            'order__customer',
            'order__vendor',
            'rider'
        ),
        tracking_number=tracking_number
    )

    # Only the customer who placed the order
    # or an administrator can access tracking.
    if not (
        is_admin(request.user)
        or delivery.order.customer_id == request.user.id
    ):
        raise PermissionDenied(
            'You are not allowed to track this delivery.'
        )

    context = {
        'delivery': delivery,
    }

    return render(
        request,
        'delivery_tracking.html',
        context
    )


# URL aliases for delivery actions
assign_delivery = delivery_detail
update_delivery_status = delivery_detail
