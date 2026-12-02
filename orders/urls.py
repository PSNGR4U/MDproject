from django.urls import path

from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('my-orders/', views.my_orders, name='my_orders'),
    path('my-orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('notifications/', views.notifications, name='notifications'),
    path('kitchen/', views.kitchen, name='kitchen'),
    path('kitchen/<int:pk>/status/',
         views.update_order_status,
         name='update_order_status'),
]