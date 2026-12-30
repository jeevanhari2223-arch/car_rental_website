from django.urls import path

from . import views

urlpatterns = [
    # Authentication (preserved paths)
    path('', views.login_view, name='login'),
    path('login/', views.login_view, name='login_alias'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    # Customer Dashboard & Fleet
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('cars/', views.car_list_view, name='car_list'),
    path('cars/<int:pk>/', views.car_detail_view, name='car_detail'),
    path('cars/<int:pk>/book/', views.book_car_view, name='book_car'),
    path('cars/<int:pk>/availability/', views.check_availability_api, name='check_availability_api'),
    path('cars/<int:pk>/favourite/', views.toggle_favourite_view, name='toggle_favourite'),

    # Bookings & Favourites
    path('bookings/', views.my_bookings_view, name='my_bookings'),
    path('bookings/<int:pk>/', views.booking_detail_view, name='booking_detail'),
    path('bookings/<int:pk>/cancel/', views.cancel_booking_view, name='cancel_booking'),
    path('favourites/', views.favourites_view, name='favourites'),

    # Profile, Support & Notifications
    path('profile/', views.profile_view, name='profile'),
    path('support/', views.support_view, name='support'),
    path('notifications/read-all/', views.mark_notifications_read_view, name='mark_notifications_read'),

    # Staff Custom Admin Overview
    path('manage/', views.admin_overview_view, name='admin_overview'),
    path('manage/bookings/<int:pk>/status/', views.admin_update_booking_status_view, name='admin_update_booking_status'),
]
