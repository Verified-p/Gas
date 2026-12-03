
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from vendors.models import Vendor
from .models import Product, ProductCategory


class ProductTests(TestCase):

    def setUp(self):

        self.vendor_user = User.objects.create_user(
            username='vendor1',
            password='TestPass123!',
            role=User.Role.VENDOR
        )

        self.vendor = Vendor.objects.create(
            owner=self.vendor_user,
            business_name='Kisii Gas Centre',
            phone_number='0712345678',
            email='gas@example.com',
            address='Kisii Town',
            town='Kisii',
            status=Vendor.Status.APPROVED
        )

        self.category = ProductCategory.objects.create(
            name='Gas Refills',
            description='LPG gas refills'
        )

        self.product = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            name='6kg Gas Refill',
            product_type=Product.ProductType.REFILL,
            brand='Example Gas',
            cylinder_size=6,
            description='A 6kg gas refill.',
            price=900,
            stock_quantity=10,
            is_available=True
        )

    def test_product_list_page_loads(self):

        response = self.client.get(
            reverse('products:list')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '6kg Gas Refill')

    def test_product_detail_page_loads(self):

        response = self.client.get(
            reverse('products:detail', args=[self.product.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Kisii Gas Centre')

    def test_pending_vendor_products_are_not_listed(self):

        self.vendor.status = Vendor.Status.PENDING
        self.vendor.save()

        response = self.client.get(
            reverse('products:list')
        )

        self.assertNotContains(response, '6kg Gas Refill')

    def test_approved_vendor_can_add_product(self):

        self.client.login(
            username='vendor1',
            password='TestPass123!'
        )

        response = self.client.post(
            reverse('products:create'),
            {
                'name': '13kg Gas Refill',
                'category': self.category.pk,
                'product_type': Product.ProductType.REFILL,
                'brand': 'Example Gas',
                'cylinder_size': '13',
                'description': '13kg gas refill.',
                'price': '2200',
                'stock_quantity': '5',
                'is_available': 'on',
            }
        )

        self.assertEqual(response.status_code, 302)

        product = Product.objects.get(
            name='13kg Gas Refill'
        )

        self.assertEqual(product.vendor, self.vendor)

    def test_vendor_cannot_edit_another_vendors_product(self):

        another_user = User.objects.create_user(
            username='vendor2',
            password='TestPass123!',
            role=User.Role.VENDOR
        )

        Vendor.objects.create(
            owner=another_user,
            business_name='Another Gas Centre',
            phone_number='0723456789',
            email='another@example.com',
            address='Kisii Town',
            town='Kisii',
            status=Vendor.Status.APPROVED
        )

        self.client.login(
            username='vendor2',
            password='TestPass123!'
        )

        response = self.client.get(
            reverse('products:edit', args=[self.product.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_category_page_loads(self):

        response = self.client.get(
            reverse('products:categories')
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Gas Refills')
