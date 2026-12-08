
from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

from .models import User

# ==========================================
# CUSTOMER REGISTRATION FORM
# ==========================================

class RegisterForm(UserCreationForm):

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Enter your email address'
        })
    )

    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter your first name'
        })
    )

    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter your last name'
        })
    )

    phone_number = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter your phone number'
        })
    )

    class Meta:
        model = User

        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'phone_number',
            'password1',
            'password2',
        ]

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account with this email address already exists.'
            )

        return email

    def save(self, commit=True):

        user = super().save(commit=False)

        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.phone_number = self.cleaned_data['phone_number']
        user.role = User.Role.CUSTOMER

        if commit:
            user.save()

        return user

# ==========================================
# LOGIN FORM
# Supports username, email and vendor name
# ==========================================

class LoginForm(AuthenticationForm):

    username = forms.CharField(
        label='Username, email or business name',
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter username, email or business name',
            'autofocus': True,
        })
    )

    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        })
    )

    def clean(self):

        identifier = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if identifier and password:

            identifier = identifier.strip()

            # First, look for an existing user by username.
            user = User.objects.filter(
                username__iexact=identifier
            ).first()

            # If not found, check the registered email.
            if user is None:
                user = User.objects.filter(
                    email__iexact=identifier
                ).first()

            # If not found, check whether it is a vendor business name.
            if user is None:

                from vendors.models import Vendor

                vendor = Vendor.objects.select_related(
                    'owner'
                ).filter(
                    business_name__iexact=identifier
                ).first()

                if vendor:
                    user = vendor.owner

            # AuthenticationForm authenticates using the username.
            if user is not None:
                self.cleaned_data['username'] = user.get_username()

        return super().clean()

# ==========================================
# PROFILE UPDATE FORM
# ==========================================

class ProfileUpdateForm(forms.ModelForm):

    class Meta:
        model = User

        fields = [
            'first_name',
            'last_name',
            'email',
            'phone_number',
            'address',
            'city',
        ]

        widgets = {
            'first_name': forms.TextInput(attrs={
                'placeholder': 'Enter your first name'
            }),

            'last_name': forms.TextInput(attrs={
                'placeholder': 'Enter your last name'
            }),

            'email': forms.EmailInput(attrs={
                'placeholder': 'Enter your email address'
            }),

            'phone_number': forms.TextInput(attrs={
                'placeholder': 'Enter your phone number'
            }),

            'address': forms.TextInput(attrs={
                'placeholder': 'Enter your address'
            }),

            'city': forms.TextInput(attrs={
                'placeholder': 'Enter your city'
            }),
        }