
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required

from .forms import RegisterForm, LoginForm, ProfileUpdateForm

from django.contrib.auth import logout
from django.views.decorators.http import require_POST


def register_view(request):

    if request.user.is_authenticated:
        return redirect('accounts:profile')

    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()

            messages.success(
                request,
                'Your account has been created successfully. You can now log in.'
            )

            return redirect('accounts:login')

    else:
        form = RegisterForm()

    return render(request, 'register.html', {
        'form': form
    })


def login_view(request):

    if request.user.is_authenticated:
        return redirect('accounts:profile')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()
            login(request, user)

            messages.success(
                request,
                f'Welcome back, {user.first_name or user.username}!'
            )

            return redirect('accounts:profile')

    else:
        form = LoginForm(request)

    return render(request, 'login.html', {
        'form': form
    })


@login_required
def profile_view(request):

    return render(request, 'profile.html', {
        'user': request.user
    })


@login_required
def edit_profile_view(request):

    if request.method == 'POST':
        form = ProfileUpdateForm(
            request.POST,
            instance=request.user
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Your profile has been updated successfully.'
            )

            return redirect('accounts:profile')

    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, 'edit_profile.html', {
        'form': form
    })


@require_POST
@login_required
def logout_view(request):

    logout(request)

    messages.success(request, 'You have logged out successfully.')

    return redirect('accounts:login')