
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from .models import Vendor


class VendorTests(TestCase):

    def setUp(self):
        self.customer = User.objects.create_user(
            username='customer1',
            password='TestPass123!',
            email='customer@example.com'
        )

        self.vendor = Vendor.objects.create(
            owner=self.customer,
            business_name='Kisii Gas Centre',
            phone_number='0712345678',
            email='gas@example.com',
            address='Kisii Town',
            town='Kisii',
            status=Vendor.Status.APPROVED
        )

    def test_vendor_registration_requires_login(self):
        response = self.client.get(
            reverse('vendors:register')
        )

        self.assertEqual(response.status_code, 302)

    def test_vendor_directory_shows_approved_vendors(self):
        response = self.client.get(
            reverse('vendors:list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Kisii Gas Centre')

    def test_vendor_dashboard_requires_approval(self):
        self.vendor.status = Vendor.Status.PENDING
        self.vendor.save()

        self.client.login(
            username='customer1',
            password='TestPass123!'
        )

        response = self.client.get(
            reverse('vendors:dashboard')
        )

        self.assertRedirects(
            response,
            reverse('vendors:profile')
        )

    def test_approved_vendor_can_access_dashboard(self):
        self.client.login(
            username='customer1',
            password='TestPass123!'
        )

        response = self.client.get(
            reverse('vendors:dashboard')
        )

        self.assertEqual(response.status_code, 200)

    def test_vendor_registration_creates_pending_application(self):
        another_customer = User.objects.create_user(
            username='customer2',
            password='TestPass123!'
        )

        self.client.login(
            username='customer2',
            password='TestPass123!'
        )

        response = self.client.post(
            reverse('vendors:register'),
            {
                'business_name': 'Sunrise LPG',
                'business_registration_number': '',
                'phone_number': '0723456789',
                'email': 'sunrise@example.com',
                'address': 'Kisii Town',
                'town': 'Kisii',
                'description': 'LPG supply business',
            }
        )

        self.assertRedirects(
            response,
            reverse('vendors:profile')
        )

        application = Vendor.objects.get(owner=another_customer)

        self.assertEqual(
            application.status,
            Vendor.Status.PENDING
        )

        self.assertEqual(
            another_customer.role,
            User.Role.CUSTOMER
        )
