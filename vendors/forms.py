
from django import forms
from .models import Vendor




class VendorRegistrationForm(forms.ModelForm):


    class Meta:
        model = Vendor

        fields = [
            'business_name',
            'business_registration_number',
            'phone_number',
            'email',
            'address',
            'town',
            'description',
        ]

        widgets = {
            'business_name': forms.TextInput(attrs={
                'placeholder': 'Enter your business name'
            }),

            'business_registration_number': forms.TextInput(attrs={
                'placeholder': 'Business registration number (optional)'
            }),

            'phone_number': forms.TextInput(attrs={
                'placeholder': 'e.g. 0712345678'
            }),

            'email': forms.EmailInput(attrs={
                'placeholder': 'Business email address'
            }),

            'address': forms.TextInput(attrs={
                'placeholder': 'Business physical address'
            }),

            'town': forms.TextInput(attrs={
                'placeholder': 'e.g. Kisii'
            }),

            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Briefly describe your LPG business'
            }),
        }


    def clean_phone_number(self):
        phone = self.cleaned_data['phone_number'].strip()

        if len(phone) < 10:
            raise forms.ValidationError(
                'Please enter a valid business phone number.'
            )

        return phone
    

