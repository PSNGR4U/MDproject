from django.urls import path

from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('my/', views.my_orders, name='my_orders'),
    path('<int:order_id>/', views.order_detail, name='order_detail'),
    path('kitchen/', views.kitchen_panel, name='kitchen_panel'),
    path('kitchen/<int:order_id>/status/', views.update_order_status, name='update_order_status'),
    path('notifications/', views.notifications_list, name='notifications'),
    path('notifications/read-all/', views.mark_notifications_read, name='mark_notifications_read'),
]