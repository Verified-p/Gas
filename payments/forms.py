
import re

from django import forms

from .models import Payment


class PaymentMethodForm(forms.Form):

    method = forms.ChoiceField(
        choices=Payment.Method.choices,
        widget=forms.RadioSelect,
        initial=Payment.Method.MPESA,
        label='Choose payment method'
    )

    phone_number = forms.CharField(
        max_length=20,
        required=False,
        label='M-Pesa phone number',
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. 0712345678',
            'autocomplete': 'tel',
            'inputmode': 'tel',
        })
    )

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number', '').strip()

        if not phone:
            return ''

        # Remove spaces, hyphens and brackets.
        phone = re.sub(r'[\s\-()]', '', phone)

        # Convert Kenyan numbers into Safaricom Daraja format.
        if phone.startswith('+254'):
            phone = phone[1:]

        elif phone.startswith('0'):
            phone = '254' + phone[1:]

        elif phone.startswith('254'):
            pass

        else:
            raise forms.ValidationError(
                'Enter a valid Kenyan phone number, for example 0712345678.'
            )

        # Kenyan mobile numbers have 9 digits after country code.
        if not re.fullmatch(r'254[17]\d{8}', phone):
            raise forms.ValidationError(
                'Enter a valid Kenyan mobile number starting with 07 or 01.'
            )

        return phone

    def clean(self):
        cleaned_data = super().clean()

        method = cleaned_data.get('method')
        phone_number = cleaned_data.get('phone_number')

        if method == Payment.Method.MPESA and not phone_number:
            self.add_error(
                'phone_number',
                'Enter the M-Pesa phone number to receive the payment request.'
            )

        if method == Payment.Method.COD:
            cleaned_data['phone_number'] = ''

        return cleaned_data
