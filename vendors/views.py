
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, redirect

from .models import Vendor
from .forms import VendorRegistrationForm

from products.models import Product
from orders.models import Order


User = get_user_model()


# ======================================================
# FORM: NEW VENDOR ACCOUNT REGISTRATION
# ======================================================

class VendorAccountForm(forms.Form):
    """
    Collect account details when someone registers as a
    vendor without already having a GASLINK KISII account.
    """

    username = forms.CharField(
        max_length=150,
        label='Username',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Choose a username',
            'autocomplete': 'username',
        })
    )

    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email',
        })
    )

    phone_number = forms.CharField(
        max_length=20,
        required=False,
        label='Personal Phone Number',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. 0712345678',
            'autocomplete': 'tel',
        })
    )

    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Create a password',
            'autocomplete': 'new-password',
        })
    )

    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your password again',
            'autocomplete': 'new-password',
        })
    )

    def clean_username(self):
        username = self.cleaned_data['username'].strip()

        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                'This username is already taken. Please choose another.'
            )

        return username

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number', '').strip()

        if phone:
            digits = ''.join(
                character for character in phone
                if character.isdigit()
            )

            if len(digits) < 10 or len(digits) > 13:
                raise forms.ValidationError(
                    'Enter a valid phone number.'
                )

        return phone

    def clean(self):
        cleaned_data = super().clean()

        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2:

            if password1 != password2:
                self.add_error(
                    'password2',
                    'The passwords do not match.'
                )
            else:
                temporary_user = User(
                    username=cleaned_data.get('username', ''),
                    email=cleaned_data.get('email', ''),
                )

                try:
                    validate_password(password1, user=temporary_user)
                except ValidationError as error:
                    self.add_error('password1', error)

        return cleaned_data


# ======================================================
# HELPER: GET THE LOGGED-IN USER'S VENDOR PROFILE
# ======================================================

def get_user_vendor(user):
    """
    Return the vendor profile belonging to a user.
    Return None when the user has no vendor profile.
    """

    if not user or not user.is_authenticated:
        return None

    try:
        return user.vendor
    except Vendor.DoesNotExist:
        return None


# ======================================================
# DECORATOR: REQUIRE AN APPROVED VENDOR
# ======================================================

def approved_vendor_required(view_func):

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        vendor = get_user_vendor(request.user)

        if vendor is None:
            messages.warning(
                request,
                'Please register your business before accessing vendor services.'
            )
            return redirect('vendors:register')

        if vendor.status != Vendor.Status.APPROVED:
            messages.warning(
                request,
                'Your business application has not yet been approved. '
                'You will be able to access vendor services after approval.'
            )
            return redirect('vendors:profile')

        return view_func(request, *args, **kwargs)

    return wrapper


# ======================================================
# VENDOR REGISTRATION
# ======================================================

def vendor_register(request):
    """
    Allow both logged-in customers and new visitors to
    register an LPG business.

    New visitors create their account and business
    application in one submission.
    """

    existing_vendor = get_user_vendor(request.user)

    # Prevent duplicate vendor applications.
    if existing_vendor:
        messages.info(
            request,
            'You have already submitted a business registration.'
        )
        return redirect('vendors:profile')

    # Do not allow administrator or rider accounts
    # to register as vendors.
    if request.user.is_authenticated:
        if request.user.role in ['RIDER', 'ADMIN']:
            messages.error(
                request,
                'This account is not permitted to register as a vendor.'
            )
            return redirect('accounts:profile')

    if request.method == 'POST':

        vendor_form = VendorRegistrationForm(request.POST)

        if request.user.is_authenticated:
            account_form = None
            account_is_valid = True
        else:
            account_form = VendorAccountForm(request.POST)
            account_is_valid = account_form.is_valid()

        vendor_is_valid = vendor_form.is_valid()

        if account_is_valid and vendor_is_valid:

            try:
                with transaction.atomic():

                    # ----------------------------------
                    # CREATE ACCOUNT FOR A NEW VENDOR
                    # ----------------------------------

                    if not request.user.is_authenticated:

                        user = User.objects.create_user(
                            username=account_form.cleaned_data['username'],
                            email=account_form.cleaned_data['email'],
                            password=account_form.cleaned_data['password1'],
                            phone_number=account_form.cleaned_data['phone_number'],
                            role='VENDOR',
                        )

                    else:
                        user = request.user

                    # ----------------------------------
                    # SAVE THE VENDOR BUSINESS PROFILE
                    # ----------------------------------

                    vendor = vendor_form.save(commit=False)

                    vendor.owner = user
                    vendor.status = Vendor.Status.PENDING
                    vendor.save()

                    # Ensure existing customer accounts
                    # receive the vendor role.
                    if user.role != 'VENDOR':
                        user.role = 'VENDOR'
                        user.save(update_fields=['role'])

                # --------------------------------------
                # LOG IN NEWLY CREATED VENDOR
                # --------------------------------------

                if not request.user.is_authenticated:
                    login(
                        request,
                        user,
                        backend=settings.AUTHENTICATION_BACKENDS[0]
                    )

                messages.success(
                    request,
                    'Your vendor account and business application '
                    'have been submitted successfully. '
                    'Your application is now awaiting administrator approval.'
                )

                return redirect('vendors:profile')

            except Exception:
                messages.error(
                    request,
                    'We could not complete your registration. '
                    'Please check your information and try again.'
                )

from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.shortcuts import render, redirect
from django.utils.text import slugify

from .models import Vendor
from .forms import VendorRegistrationForm, VendorAccountForm

from products.models import Product
from orders.models import Order


User = get_user_model()


# ======================================================
# HELPER: GET THE LOGGED-IN USER'S VENDOR PROFILE
# ======================================================

def get_user_vendor(user):
    """
    Return the vendor profile belonging to a user.
    Return None when the user has no vendor profile.
    """

    if not user or not user.is_authenticated:
        return None

    try:
        return user.vendor
    except Vendor.DoesNotExist:
        return None


# ======================================================
# HELPER: GENERATE A UNIQUE INTERNAL USERNAME
# ======================================================

def generate_vendor_username(business_name):
    """
    Generate a unique Django username from the business name.

    Vendors will use their business name as their login
    identifier. This username is used internally by Django.
    """

    base_username = slugify(business_name).replace('-', '_')

    if not base_username:
        base_username = 'vendor'

    base_username = base_username[:130]

    username = base_username
    counter = 1

    while User.objects.filter(
        username__iexact=username
    ).exists():

        suffix = f'_{counter}'
        username = f'{base_username[:150 - len(suffix)]}{suffix}'
        counter += 1

    return username


# ======================================================
# DECORATOR: REQUIRE AN APPROVED VENDOR
# ======================================================

def approved_vendor_required(view_func):

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        vendor = get_user_vendor(request.user)

        if vendor is None:
            messages.warning(
                request,
                'Please register your business before accessing vendor services.'
            )
            return redirect('vendors:register')

        if vendor.status != Vendor.Status.APPROVED:
            messages.warning(
                request,
                'Your business application is awaiting administrator approval. '
                'Vendor management features are unavailable until approval.'
            )
            return redirect('vendors:application_submitted')

        if not request.user.is_active:
            messages.error(
                request,
                'Your account is currently inactive. Please contact the administrator.'
            )
            return redirect('accounts:login')

        return view_func(request, *args, **kwargs)

    return wrapper


# ======================================================
# VENDOR REGISTRATION
# ======================================================

def vendor_register(request):
    """
    Allow new visitors and existing eligible customers
    to submit a vendor application.

    New visitors create their account and business profile
    in one submission.

    New vendor accounts remain inactive until approval.
    """

    existing_vendor = get_user_vendor(request.user)

    # Prevent duplicate vendor applications.
    if existing_vendor:

        if existing_vendor.status == Vendor.Status.APPROVED:
            messages.info(
                request,
                'Your business is already registered and approved.'
            )
            return redirect('vendors:dashboard')

        return redirect('vendors:application_submitted')

    # Restrict administrative and rider accounts.
    if request.user.is_authenticated:

        if request.user.role in ['RIDER', 'ADMIN']:
            messages.error(
                request,
                'This account is not permitted to register as a vendor.'
            )
            return redirect('accounts:profile')

    # --------------------------------------------------
    # PROCESS REGISTRATION SUBMISSION
    # --------------------------------------------------

    if request.method == 'POST':

        vendor_form = VendorRegistrationForm(request.POST)

        if request.user.is_authenticated:
            account_form = None
            account_is_valid = True

        else:
            account_form = VendorAccountForm(request.POST)
            account_is_valid = account_form.is_valid()

        vendor_is_valid = vendor_form.is_valid()

        if account_is_valid and vendor_is_valid:

            try:

                with transaction.atomic():

                    # ----------------------------------
                    # CREATE NEW VENDOR ACCOUNT
                    # ----------------------------------

                    if not request.user.is_authenticated:

                        business_name = vendor_form.cleaned_data[
                            'business_name'
                        ]

                        username = generate_vendor_username(
                            business_name
                        )

                        user = User.objects.create_user(
                            username=username,
                            email=account_form.cleaned_data['email'],
                            password=account_form.cleaned_data['password1'],
                            first_name=account_form.cleaned_data['first_name'],
                            last_name=account_form.cleaned_data['last_name'],
                            role=User.Role.VENDOR,
                            is_active=False,
                        )

                    else:

                        user = request.user

                        # Existing eligible customer account
                        # becomes a vendor account.
                        user.role = User.Role.VENDOR

                        user.save(
                            update_fields=['role']
                        )

                    # ----------------------------------
                    # CREATE BUSINESS PROFILE
                    # ----------------------------------

                    vendor = vendor_form.save(commit=False)

                    vendor.owner = user
                    vendor.status = Vendor.Status.PENDING

                    vendor.save()

                # --------------------------------------
                # REGISTRATION SUCCESS
                # --------------------------------------

                messages.success(
                    request,
                    'Your vendor application has been submitted successfully. '
                    'It is now awaiting administrator approval.'
                )

                return redirect(
                    'vendors:application_submitted'
                )

            except IntegrityError:

                messages.error(
                    request,
                    'We could not complete your application because '
                    'some registration information is already in use. '
                    'Please review your details and try again.'
                )

        else:

            messages.error(
                request,
                'Please correct the errors highlighted below.'
            )

    # --------------------------------------------------
    # DISPLAY EMPTY REGISTRATION FORMS
    # --------------------------------------------------

    else:

        vendor_form = VendorRegistrationForm(
            initial={
                'email': (
                    request.user.email
                    if request.user.is_authenticated
                    else ''
                ),

                'phone_number': (
                    request.user.phone_number
                    if request.user.is_authenticated
                    else ''
                ),

                'town': (
                    request.user.city or 'Kisii'
                    if request.user.is_authenticated
                    else 'Kisii'
                ),

                'county': 'Kisii County',
            }
        )

        if request.user.is_authenticated:
            account_form = None

        else:
            account_form = VendorAccountForm()

    return render(
        request,
        'vendor_register.html',
        {
            'form': vendor_form,
            'account_form': account_form,
            'page_title': 'Register Your Business',
            'is_edit': False,
            'is_new_vendor': not request.user.is_authenticated,
        }
    )


# ======================================================
# VENDOR APPLICATION CONFIRMATION
# ======================================================

def vendor_application_submitted(request):
    """
    Display a confirmation page after vendor registration.

    This page does not expose private application information.
    """

    return render(
        request,
        'vendor_application_submitted.html'
    )


# ======================================================
# VENDOR BUSINESS PROFILE
# ======================================================

@login_required
def vendor_profile(request):

    vendor = get_user_vendor(request.user)

    if vendor is None:

        messages.info(
            request,
            'You have not registered your business yet.'
        )

        return redirect('vendors:register')

    products = Product.objects.filter(
        vendor=vendor
    ).select_related(
        'category'
    ).order_by(
        '-created_at'
    )

    all_orders = Order.objects.filter(
        vendor=vendor
    )

    recent_orders = all_orders.select_related(
        'customer'
    ).order_by(
        '-created_at'
    )[:5]

    context = {
        'vendor': vendor,

        'products': products,

        'recent_orders': recent_orders,

        'product_count': products.count(),

        'order_count': all_orders.count(),

        'available_products': products.filter(
            is_available=True,
            stock_quantity__gt=0
        ).count(),

        'pending_orders': all_orders.filter(
            status=Order.Status.PENDING
        ).count(),

        'map_location': vendor.map_directions_url,
    }

    return render(
        request,
        'vendor_profile.html',
        context
    )


# ======================================================
# EDIT VENDOR BUSINESS PROFILE
# ======================================================

@login_required
def vendor_edit(request):

    vendor = get_user_vendor(request.user)

    if vendor is None:

        messages.warning(
            request,
            'Please register your business before editing a profile.'
        )

        return redirect('vendors:register')

    if request.method == 'POST':

        form = VendorRegistrationForm(
            request.POST,
            instance=vendor
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Your business information and location have been updated successfully.'
            )

            return redirect('vendors:profile')

        messages.error(
            request,
            'Please correct the errors highlighted below.'
        )

    else:

        form = VendorRegistrationForm(
            instance=vendor
        )

    return render(
        request,
        'vendor_register.html',
        {
            'form': form,
            'vendor': vendor,
            'is_edit': True,
            'is_new_vendor': False,
            'account_form': None,
            'page_title': 'Edit Business Profile',
        }
    )


# ======================================================
# VENDOR DASHBOARD
# ======================================================

@approved_vendor_required
def vendor_dashboard(request):

    vendor = get_user_vendor(request.user)

    products = Product.objects.filter(
        vendor=vendor
    ).select_related(
        'category'
    )

    orders = Order.objects.filter(
        vendor=vendor
    )

    context = {

        'vendor': vendor,

        # PRODUCT STATISTICS

        'products': products,

        'product_count': products.count(),

        'available_products': products.filter(
            is_available=True,
            stock_quantity__gt=0
        ).count(),

        'out_of_stock_products': products.filter(
            stock_quantity__lte=0
        ).count(),

        'unavailable_products': products.filter(
            is_available=False
        ).count(),

        # ORDER STATISTICS

        'orders': orders.select_related(
            'customer'
        ).order_by('-created_at')[:5],

        'order_count': orders.count(),

        'pending_orders': orders.filter(
            status=Order.Status.PENDING
        ).count(),

        'confirmed_orders': orders.filter(
            status=Order.Status.CONFIRMED
        ).count(),

        'processing_orders': orders.filter(
            status=Order.Status.PROCESSING
        ).count(),

        'completed_orders': orders.filter(
            status=Order.Status.COMPLETED
        ).count(),

        # BUSINESS LOCATION

        'map_location': vendor.map_directions_url,
    }

    return render(
        request,
        'vendor_dashboard.html',
        context
    )


# ======================================================
# CUSTOMER: SEARCH AND DISCOVER APPROVED VENDORS
# ======================================================

def vendor_list(request):

    search_query = request.GET.get(
        'q',
        ''
    ).strip()

    # Only approved vendors appear in the public directory.
    vendors = Vendor.objects.filter(
        status=Vendor.Status.APPROVED
    )

    if search_query:

        matching_product_vendor_ids = Product.objects.filter(
            vendor__status=Vendor.Status.APPROVED,
            is_available=True,
            stock_quantity__gt=0
        ).filter(
            Q(name__icontains=search_query) |
            Q(brand__icontains=search_query)
        ).values_list(
            'vendor_id',
            flat=True
        ).distinct()

        vendors = vendors.filter(
            Q(business_name__icontains=search_query) |
            Q(town__icontains=search_query) |
            Q(county__icontains=search_query) |
            Q(address__icontains=search_query) |
            Q(landmark__icontains=search_query) |
            Q(id__in=matching_product_vendor_ids)
        )

    vendors = vendors.order_by(
        'business_name'
    ).distinct()

    return render(
        request,
        'vendor_list.html',
        {
            'vendors': vendors,
            'search_query': search_query,
        }
    )


# ======================================================
# VENDOR: MANAGE CUSTOMER ORDERS
# ======================================================

@approved_vendor_required
def vendor_orders(request):

    vendor = get_user_vendor(request.user)

    orders = Order.objects.filter(
        vendor=vendor
    ).select_related(
        'customer'
    ).prefetch_related(
        'items'
    ).order_by(
        '-created_at'
    )

    context = {

        'vendor': vendor,

        'orders': orders,

        'order_count': orders.count(),

        'pending_orders_count': orders.filter(
            status=Order.Status.PENDING
        ).count(),

        'completed_orders_count': orders.filter(
            status=Order.Status.COMPLETED
        ).count(),
    }

    return render(
        request,
        'vendor_orders.html',
        context
    )
