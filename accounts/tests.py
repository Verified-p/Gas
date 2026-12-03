
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountsTests(TestCase):

    def test_customer_registration(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'testcustomer',
                'first_name': 'Test',
                'last_name': 'Customer',
                'email': 'test@example.com',
                'phone_number': '0712345678',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
            }
        )

        self.assertRedirects(
            response,
            reverse('accounts:login')
        )

        user = User.objects.get(username='testcustomer')

        self.assertEqual(user.role, User.Role.CUSTOMER)

    def test_profile_requires_login(self):
        response = self.client.get(
            reverse('accounts:profile')
        )

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"
        )

    def test_logged_in_user_can_view_profile(self):
        user = User.objects.create_user(
            username='testuser',
            password='TestPass123!'
        )

        self.client.login(
            username='testuser',
            password='TestPass123!'
        )

        response = self.client.get(
            reverse('accounts:profile')
        )

        self.assertEqual(response.status_code, 200)
