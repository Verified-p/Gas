
from django.urls import path
from . import views

app_name = 'products'

urlpatterns = [
    path('', views.product_list, name='list'),

    path('categories/', views.categories_view, name='categories'),

    path('add/', views.product_create, name='create'),

    path('<int:pk>/', views.product_detail, name='detail'),

    path('<int:pk>/edit/', views.product_edit, name='edit'),
]
