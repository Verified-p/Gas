
from django import forms
from .models import Product


class ProductForm(forms.ModelForm):

    class Meta:
        model = Product

        fields = [
            'name',
            'category',
            'product_type',
            'brand',
            'cylinder_size',
            'description',
            'price',
            'stock_quantity',
            'image',
            'is_available',
        ]

        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'Enter product name'
            }),

            'brand': forms.TextInput(attrs={
                'placeholder': 'Enter brand name (optional)'
            }),

            'cylinder_size': forms.NumberInput(attrs={
                'placeholder': 'e.g. 6 or 13',
                'step': '0.01',
                'min': '0.01'
            }),

            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Describe the product'
            }),

            'price': forms.NumberInput(attrs={
                'placeholder': 'Enter price in KSh',
                'min': '0.01',
                'step': '0.01'
            }),

            'stock_quantity': forms.NumberInput(attrs={
                'min': '0'
            }),

            'image': forms.ClearableFileInput(),

            'is_available': forms.CheckboxInput(),
        }

    def clean_price(self):
        price = self.cleaned_data['price']

        if price <= 0:
            raise forms.ValidationError(
                'Product price must be greater than zero.'
            )

        return price

    def clean_cylinder_size(self):
        size = self.cleaned_data.get('cylinder_size')
        product_type = self.cleaned_data.get('product_type')

        if product_type in [
            Product.ProductType.REFILL,
            Product.ProductType.EXCHANGE,
            Product.ProductType.CYLINDER,
        ] and not size:
            raise forms.ValidationError(
                'Please specify the cylinder size in kilograms.'
            )

        return size

    def clean(self):
        cleaned_data = super().clean()

        stock = cleaned_data.get('stock_quantity')
        available = cleaned_data.get('is_available')

        if stock == 0 and available:
            self.add_error(
                'stock_quantity',
                'A product with zero stock cannot be marked as available.'
            )

        return cleaned_data
