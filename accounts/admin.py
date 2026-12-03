
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    list_display = (
        'username',
        'first_name',
        'last_name',
        'email',
        'phone_number',
        'role',
        'is_active',
        'is_staff',
    )

    list_filter = (
        'role',
        'is_active',
        'is_staff',
    )

    fieldsets = UserAdmin.fieldsets + (
        ('GASLINK Information', {
            'fields': (
                'role',
                'phone_number',
                'address',
                'city',
            )
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('GASLINK Information', {
            'fields': (
                'role',
                'phone_number',
                'address',
                'city',
            )
        }),
    )
