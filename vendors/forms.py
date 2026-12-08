
from urllib.parse import urlparse

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.db.models.functions import Lower

from .models import Vendor


User = get_user_model()


# ==========================================================
# VENDOR BUSINESS REGISTRATION FORM
# ==========================================================

class VendorRegistrationForm(forms.ModelForm):

    class Meta:
        model = Vendor

        fields = [
            # Business information
            'business_name',
            'business_registration_number',
            'description',
            'phone_number',
            'email',
            'website',

            # Business location
            'address',
            'landmark',
            'town',
            'county',
            'latitude',
            'longitude',
            'google_maps_url',

            # Business operations
            'business_hours',
            'delivery_available',
            'pickup_available',
            'service_area',
        ]

        widgets = {
            # BUSINESS INFORMATION

            'business_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your business name',
                'autocomplete': 'organization',
            }),

            'business_registration_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Business registration number (optional)',
            }),

            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Describe your LPG business and the products you offer',
            }),

            'phone_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 0712345678',
                'autocomplete': 'tel',
            }),

            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Business email address',
                'autocomplete': 'email',
            }),

            'website': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://www.example.com',
            }),

            # BUSINESS LOCATION

            'address': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your physical business address',
            }),

            'landmark': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Near Kisii Teaching and Referral Hospital',
            }),

            'town': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Kisii',
            }),

            'county': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Kisii County',
            }),

            'latitude': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. -0.6817',
                'step': 'any',
            }),

            'longitude': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 34.7667',
                'step': 'any',
            }),

            'google_maps_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'Paste your Google Maps sharing link',
            }),

            # BUSINESS OPERATIONS

            'business_hours': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Monday-Saturday, 8:00 AM - 6:00 PM',
            }),

            'delivery_available': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),

            'pickup_available': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),

            'service_area': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Describe the areas where you deliver LPG products',
            }),
        }

        labels = {
            'business_name': 'Business Name',
            'business_registration_number': 'Business Registration Number',
            'description': 'Business Description',
            'phone_number': 'Business Phone Number',
            'email': 'Business Email',
            'website': 'Business Website',

            'address': 'Physical Business Address',
            'landmark': 'Nearby Landmark',
            'town': 'Town',
            'county': 'County',
            'latitude': 'GPS Latitude',
            'longitude': 'GPS Longitude',
            'google_maps_url': 'Google Maps Location Link',

            'business_hours': 'Operating Hours',
            'delivery_available': 'Do you offer delivery?',
            'pickup_available': 'Do you allow customer pickup?',
            'service_area': 'Delivery Service Areas',
        }

        help_texts = {
            'latitude': 'Enter the latitude from your Google Maps location.',
            'longitude': 'Enter the longitude from your Google Maps location.',
            'google_maps_url': (
                'Open Google Maps, select your business location, '
                'and copy its sharing link.'
            ),
            'service_area': (
                'List towns or areas where customers can receive deliveries.'
            ),
        }

    # ------------------------------------------------------
    # BUSINESS NAME VALIDATION
    # ------------------------------------------------------

    def clean_business_name(self):
        business_name = self.cleaned_data['business_name'].strip()

        if not business_name:
            raise forms.ValidationError(
                'Please provide your business name.'
            )

        existing_vendors = Vendor.objects.annotate(
            normalized_name=Lower('business_name')
        ).filter(
            normalized_name=business_name.lower()
        )

        if self.instance and self.instance.pk:
            existing_vendors = existing_vendors.exclude(
                pk=self.instance.pk
            )

        if existing_vendors.exists():
            raise forms.ValidationError(
                'A business with this name is already registered.'
            )

        return business_name

    # ------------------------------------------------------
    # PHONE NUMBER VALIDATION
    # ------------------------------------------------------

    def clean_phone_number(self):
        phone = self.cleaned_data['phone_number'].strip()

        digits = ''.join(
            character for character in phone
            if character.isdigit()
        )

        if len(digits) < 10 or len(digits) > 13:
            raise forms.ValidationError(
                'Please enter a valid business phone number.'
            )

        if not phone.startswith(('+', '0', '7', '1')):
            raise forms.ValidationError(
                'Please enter a valid phone number.'
            )

        return phone

    # ------------------------------------------------------
    # GOOGLE MAPS LINK VALIDATION
    # ------------------------------------------------------

    def clean_google_maps_url(self):
        url = self.cleaned_data.get('google_maps_url', '').strip()

        if not url:
            return url

        parsed_url = urlparse(url)

        allowed_domains = (
            'google.com',
            'maps.google.com',
            'maps.app.goo.gl',
            'goo.gl',
        )

        hostname = (parsed_url.hostname or '').lower()

        valid_domain = any(
            hostname == domain or hostname.endswith('.' + domain)
            for domain in allowed_domains
        )

        if (
            parsed_url.scheme not in ('http', 'https')
            or not valid_domain
        ):
            raise forms.ValidationError(
                'Please provide a valid Google Maps sharing link.'
            )

        return url

    # ------------------------------------------------------
    # BUSINESS EMAIL VALIDATION
    # ------------------------------------------------------

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        existing = Vendor.objects.filter(email__iexact=email)

        if self.instance and self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise forms.ValidationError(
                'This business email is already registered.'
            )

        return email

    # ------------------------------------------------------
    # LOCATION VALIDATION
    # ------------------------------------------------------

    def clean(self):
        cleaned_data = super().clean()

        latitude = cleaned_data.get('latitude')
        longitude = cleaned_data.get('longitude')

        if (latitude is None) != (longitude is None):
            self.add_error(
                'latitude',
                'Enter both latitude and longitude, or leave both empty.'
            )

        if latitude is not None:
            if not -90 <= latitude <= 90:
                self.add_error(
                    'latitude',
                    'Latitude must be between -90 and 90.'
                )

        if longitude is not None:
            if not -180 <= longitude <= 180:
                self.add_error(
                    'longitude',
                    'Longitude must be between -180 and 180.'
                )

        return cleaned_data


# ==========================================================
# VENDOR ACCOUNT CREATION FORM
# ==========================================================

class VendorAccountForm(UserCreationForm):

    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your first name',
            'autocomplete': 'given-name',
        })
    )

    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your last name',
            'autocomplete': 'family-name',
        })
    )

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your account email',
            'autocomplete': 'email',
        })
    )

    password1 = forms.CharField(
        label='Create Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Create a strong password',
            'autocomplete': 'new-password',
        })
    )

    password2 = forms.CharField(
        label='Confirm Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm your password',
            'autocomplete': 'new-password',
        })
    )

    class Meta:
        model = User

        fields = [
            'first_name',
            'last_name',
            'email',
            'password1',
            'password2',
        ]

    # ------------------------------------------------------
    # EMAIL VALIDATION
    # ------------------------------------------------------

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account with this email address already exists.'
            )

        return email

    # ------------------------------------------------------
    # ACCOUNT CREATION
    # ------------------------------------------------------

    def save(self, commit=True):
        user = super().save(commit=False)

        user.first_name = self.cleaned_data['first_name'].strip()
        user.last_name = self.cleaned_data['last_name'].strip()
        user.email = self.cleaned_data['email'].lower()

        # The account is created as a vendor.
        user.role = User.Role.VENDOR

        # Vendors must wait for administrator approval.
        # They must not be able to log in before approval.
        user.is_active = False

        if commit:
            user.save()

        return user
