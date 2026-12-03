
from django import forms

class CheckoutForm(forms.Form):

    recipient_name = forms.CharField(
        max_length=150,
        label="Recipient's Full Name",
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter recipient name'
        })
    )

    delivery_phone = forms.CharField(
        max_length=20,
        label='Delivery Phone Number',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. 0712345678'
        })
    )

    delivery_address = forms.CharField(
        max_length=255,
        label='Delivery Address',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Estate, building, street or landmark'
        })
    )

    delivery_town = forms.CharField(
        max_length=100,
        initial='Kisii',
        label='Town',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your town'
        })
    )

    delivery_notes = forms.CharField(
        required=False,
        label='Additional Delivery Instructions',
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Optional instructions for the delivery'
        })
    )

    def clean_delivery_phone(self):
        phone = self.cleaned_data['delivery_phone'].strip()

        allowed_characters = phone.replace('+', '').replace(' ', '').replace('-', '')

        if not allowed_characters.isdigit():
            raise forms.ValidationError(
                'Enter a valid phone number.'
            )

        if len(allowed_characters) < 9 or len(allowed_characters) > 15:
            raise forms.ValidationError(
                'Enter a valid phone number.'
            )

        return phone