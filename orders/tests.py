
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from vendors.models import Vendor
from products.models import Product, ProductCategory
from .models import Order, OrderItem

User = get_user_model()

class OrdersAppTests(TestCase):

    def setUp(self):
        self.customer = User.objects.create_user(
            username='customer1',
            email='customer@example.com',
            password='testpassword123'
        )

        self.vendor_user_a = User.objects.create_user(
            username='vendor1',
            email='vendor1@example.com',
            password='testpassword123'
        )

        self.vendor_user_b = User.objects.create_user(
            username='vendor2',
            email='vendor2@example.com',
            password='testpassword123'
        )

        self.vendor_a = Vendor.objects.create(
            owner=self.vendor_user_a,
            business_name='Kisii Gas Centre',
            phone_number='0711111111',
            email='vendor1@example.com',
            address='Kisii Town',
            town='Kisii',
            status=Vendor.Status.APPROVED
        )

        self.vendor_b = Vendor.objects.create(
            owner=self.vendor_user_b,
            business_name='Reliable Gas Suppliers',
            phone_number='0722222222',
            email='vendor2@example.com',
            address='Kisii Town',
            town='Kisii',
            status=Vendor.Status.APPROVED
        )

        self.category = ProductCategory.objects.create(
            name='Gas Refills',
            description='LPG gas refills'
        )

        self.product_a = Product.objects.create(
            vendor=self.vendor_a,
            category=self.category,
            name='6kg Gas Refill',
            product_type=Product.ProductType.REFILL,
            brand='Example Brand',
            cylinder_size=6,
            description='A 6kg LPG refill.',
            price=Decimal('900.00'),
            stock_quantity=10,
            is_available=True
        )

        self.product_b = Product.objects.create(
            vendor=self.vendor_b,
            category=self.category,
            name='13kg Gas Refill',
            product_type=Product.ProductType.REFILL,
            brand='Example Brand',
            cylinder_size=13,
            description='A 13kg LPG refill.',
            price=Decimal('2500.00'),
            stock_quantity=5,
            is_available=True
        )

    def test_cart_page_loads(self):
        response = self.client.get(reverse('orders:cart'))

        self.assertEqual(response.status_code, 200)

    def test_add_product_to_cart(self):
        response = self.client.post(
            reverse(
                'orders:add_to_cart',
                args=[self.product_a.id]
            ),
            {'quantity': 2}
        )

        self.assertRedirects(
            response,
            reverse('orders:cart')
        )

        cart = self.client.session['gaslink_cart']

        self.assertEqual(cart[str(self.product_a.id)], 2)

    def test_checkout_requires_login(self):
        response = self.client.get(reverse('orders:checkout'))

        self.assertEqual(response.status_code, 302)

    def test_multi_vendor_checkout_creates_separate_orders(self):
        self.client.login(
            username='customer1',
            password='testpassword123'
        )

        session = self.client.session

        session['gaslink_cart'] = {
            str(self.product_a.id): 2,
            str(self.product_b.id): 1,
        }

        session.save()

        response = self.client.post(
            reverse('orders:checkout'),
            {
                'recipient_name': 'Test Customer',
                'delivery_phone': '0712345678',
                'delivery_address': 'Kisii Town',
                'delivery_town': 'Kisii',
                'delivery_notes': 'Call on arrival',
            }
        )

        self.assertRedirects(
            response,
            reverse('orders:success')
        )

        orders = Order.objects.filter(customer=self.customer)

        self.assertEqual(orders.count(), 2)

        self.assertEqual(
            orders.filter(vendor=self.vendor_a).count(),
            1
        )

        self.assertEqual(
            orders.filter(vendor=self.vendor_b).count(),
            1
        )

        order_a = orders.get(vendor=self.vendor_a)
        order_b = orders.get(vendor=self.vendor_b)

        self.assertEqual(order_a.subtotal, Decimal('1800.00'))
        self.assertEqual(order_b.subtotal, Decimal('2500.00'))

        self.assertEqual(order_a.total_amount, Decimal('1800.00'))
        self.assertEqual(order_b.total_amount, Decimal('2500.00'))

        self.assertEqual(order_a.items.count(), 1)
        self.assertEqual(order_b.items.count(), 1)

        self.product_a.refresh_from_db()
        self.product_b.refresh_from_db()

        self.assertEqual(self.product_a.stock_quantity, 8)
        self.assertEqual(self.product_b.stock_quantity, 4)

    def test_checkout_fails_if_stock_is_insufficient(self):
        self.client.login(
            username='customer1',
            password='testpassword123'
        )

        session = self.client.session

        session['gaslink_cart'] = {
            str(self.product_a.id): 20,
            str(self.product_b.id): 1,
        }

        session.save()

        response = self.client.post(
            reverse('orders:checkout'),
            {
                'recipient_name': 'Test Customer',
                'delivery_phone': '0712345678',
                'delivery_address': 'Kisii Town',
                'delivery_town': 'Kisii',
                'delivery_notes': '',
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

        self.product_a.refresh_from_db()
        self.product_b.refresh_from_db()

        self.assertEqual(self.product_a.stock_quantity, 10)
        self.assertEqual(self.product_b.stock_quantity, 5)

    def test_customer_cannot_view_another_customers_order(self):
        order = Order.objects.create(
            customer=self.customer,
            vendor=self.vendor_a,
            recipient_name='Test Customer',
            delivery_phone='0712345678',
            delivery_address='Kisii Town',
            delivery_town='Kisii',
            subtotal=Decimal('900.00'),
            total_amount=Decimal('900.00')
        )

        another_customer = User.objects.create_user(
            username='customer2',
            email='customer2@example.com',
            password='testpassword123'
        )

        self.client.login(
            username='customer2',
            password='testpassword123'
        )

        response = self.client.get(
            reverse('orders:order_detail', args=[order.pk])
        )

        self.assertEqual(response.status_code, 404)