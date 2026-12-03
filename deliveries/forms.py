
from django import forms
from django.core.exceptions import ValidationError

from accounts.models import User
from .models import Delivery


class DeliveryAssignmentForm(forms.ModelForm):

    class Meta:
        model = Delivery
        fields = ['rider']

        widgets = {
            'rider': forms.Select(attrs={
                'class': 'form-control',
            }),
        }

        labels = {
            'rider': 'Assign Delivery Rider',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Only users registered as riders can be selected.
        self.fields['rider'].queryset = User.objects.filter(
            role=User.Role.RIDER,
            is_active=True
        ).order_by('username')

        self.fields['rider'].empty_label = 'Select a delivery rider'

    def clean_rider(self):
        rider = self.cleaned_data.get('rider')

        if rider and rider.role != User.Role.RIDER:
            raise ValidationError(
                'Only registered riders can be assigned deliveries.'
            )

        if rider and not rider.is_active:
            raise ValidationError(
                'This rider account is currently inactive.'
            )

        return rider


class DeliveryStatusUpdateForm(forms.ModelForm):

    class Meta:
        model = Delivery
        fields = [
            'status',
            'failure_reason',
        ]

        widgets = {
            'status': forms.Select(attrs={
                'class': 'form-control',
            }),

            'failure_reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Explain why the delivery failed, if applicable.',
            }),
        }

        labels = {
            'status': 'Update Delivery Status',
            'failure_reason': 'Reason for Failed Delivery',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Riders should only be able to update delivery progress.
        # Assignment and cancellation are managed separately.
        self.fields['status'].choices = [
            (Delivery.Status.PICKED_UP, 'Picked Up'),
            (Delivery.Status.IN_TRANSIT, 'In Transit'),
            (Delivery.Status.DELIVERED, 'Delivered'),
            (Delivery.Status.FAILED, 'Failed'),
        ]

    def clean(self):
        cleaned_data = super().clean()

        status = cleaned_data.get('status')
        failure_reason = cleaned_data.get('failure_reason')

        if status == Delivery.Status.FAILED and not failure_reason:
            self.add_error(
                'failure_reason',
                'Please provide a reason for the failed delivery.'
            )

        return cleaned_data
