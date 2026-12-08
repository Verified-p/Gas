
from django.db import migrations


DEFAULT_CATEGORIES = [
    {
        'name': 'LPG Gas Refills',
        'description': 'LPG gas refill products in different cylinder sizes.',
    },
    {
        'name': 'Gas Cylinders',
        'description': 'Complete and empty LPG gas cylinders.',
    },
    {
        'name': 'Cylinder Exchanges',
        'description': 'LPG cylinder exchange services and products.',
    },
    {
        'name': 'Gas Accessories',
        'description': 'Gas regulators, hoses, valves and related accessories.',
    },
    {
        'name': 'Gas Cookers',
        'description': 'Single burner, double burner and other gas cookers.',
    },
    {
        'name': 'Gas Safety Equipment',
        'description': 'Gas leak detectors and other LPG safety equipment.',
    },
]


def create_default_categories(apps, schema_editor):
    ProductCategory = apps.get_model(
        'products',
        'ProductCategory'
    )

    for category in DEFAULT_CATEGORIES:
        ProductCategory.objects.get_or_create(
            name=category['name'],
            defaults={
                'description': category['description'],
            }
        )


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(
            create_default_categories,
            migrations.RunPython.noop,
        ),
    ]
