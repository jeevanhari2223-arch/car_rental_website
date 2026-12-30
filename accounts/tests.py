from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Car, Favourite, Notification, SupportTicket, UserProfile


class DriveGoPlatformTests(TestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            username='arjun', email='arjun@example.com', password='StrongPassword123!'
        )
        self.user2 = User.objects.create_user(
            username='meera', email='meera@example.com', password='StrongPassword123!'
        )
        self.staff = User.objects.create_superuser(
            username='admin_dg', email='admin@drivego.in', password='AdminPassword123!'
        )
        self.car = Car.objects.create(
            brand='Hyundai',
            name='Creta SX (O)',
            category='SUV',
            model_year=2024,
            fuel_type='Diesel',
            transmission='Automatic',
            seats=5,
            price_per_day=Decimal('3500.00'),
            location='Bengaluru',
            description='Comfortable mid-size SUV.',
            features='Sunroof, ADAS, Wireless Charger',
            is_available=True,
            is_recommended=True,
        )
        self.unavailable_car = Car.objects.create(
            brand='Toyota',
            name='Fortuner',
            category='Luxury SUV',
            model_year=2024,
            fuel_type='Diesel',
            transmission='Automatic',
            seats=7,
            price_per_day=Decimal('6500.00'),
            location='Jaipur',
            description='Full-size SUV.',
            is_available=False,
        )
        self.today = timezone.localdate()

    def test_auth_login_redirects_to_dashboard(self):
        resp = self.client.post(
            reverse('login'),
            {'username': 'arjun', 'password': 'StrongPassword123!'},
        )
        self.assertRedirects(resp, reverse('dashboard'))

    def test_protected_pages_require_login(self):
        for name in ['dashboard', 'car_list', 'my_bookings', 'favourites', 'profile', 'support']:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse('login'), resp.url)

    def test_register_creates_user_and_profile(self):
        resp = self.client.post(
            reverse('register'),
            {
                'full_name': 'Karan Verma',
                'username': 'karan_v',
                'email': 'karan@example.com',
                'password': 'SafePassword99!',
                'confirm_password': 'SafePassword99!',
            },
        )
        self.assertRedirects(resp, reverse('login'))
        user = User.objects.get(username='karan_v')
        self.assertTrue(UserProfile.objects.filter(user=user, full_name='Karan Verma').exists())
        self.assertTrue(Notification.objects.filter(user=user).exists())

    def test_dashboard_and_listings_render_cars_from_db(self):
        self.client.force_login(self.user1)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Rent a Car for Your Next Journey')
        self.assertContains(resp, 'Hyundai Creta SX (O)')

        list_resp = self.client.get(reverse('car_list'), {'location': 'Bengaluru'})
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Hyundai Creta SX (O)')
        self.assertNotContains(list_resp, 'Toyota Fortuner')

    def test_booking_calculates_server_side_and_ignores_tampered_price(self):
        self.client.force_login(self.user1)
        pickup = self.today + timedelta(days=2)
        ret = self.today + timedelta(days=5)  # 3 days -> ₹10,500
        resp = self.client.post(
            reverse('book_car', kwargs={'pk': self.car.pk}),
            {
                'pickup_location': 'Bengaluru',
                'pickup_date': pickup.isoformat(),
                'return_date': ret.isoformat(),
                'total_price': '1.00',  # Attempted spoof
                'total_days': '999',    # Attempted spoof
            },
        )
        self.assertEqual(resp.status_code, 302)
        booking = Booking.objects.get(user=self.user1)
        self.assertEqual(booking.total_days, 3)
        self.assertEqual(booking.total_price, Decimal('10500.00'))
        self.assertEqual(booking.status, Booking.STATUS_PENDING)
        self.assertTrue(booking.booking_reference.startswith('DRV-'))

    def test_prevent_overlapping_booking_and_unavailable_car(self):
        pickup = self.today + timedelta(days=2)
        ret = self.today + timedelta(days=5)
        Booking.objects.create(
            user=self.user1,
            car=self.car,
            pickup_location='Bengaluru',
            pickup_date=pickup,
            return_date=ret,
            total_days=3,
            total_price=Decimal('10500.00'),
            status=Booking.STATUS_CONFIRMED,
        )
        self.client.force_login(self.user2)
        overlap = self.client.post(
            reverse('book_car', kwargs={'pk': self.car.pk}),
            {
                'pickup_location': 'Bengaluru',
                'pickup_date': (self.today + timedelta(days=3)).isoformat(),
                'return_date': (self.today + timedelta(days=6)).isoformat(),
            },
        )
        self.assertEqual(overlap.status_code, 200)
        self.assertEqual(Booking.objects.filter(user=self.user2).count(), 0)

        unavail = self.client.post(
            reverse('book_car', kwargs={'pk': self.unavailable_car.pk}),
            {
                'pickup_location': 'Jaipur',
                'pickup_date': (self.today + timedelta(days=10)).isoformat(),
                'return_date': (self.today + timedelta(days=12)).isoformat(),
            },
        )
        self.assertEqual(unavail.status_code, 200)
        self.assertEqual(Booking.objects.filter(user=self.user2).count(), 0)

    def test_user_cannot_access_or_cancel_another_users_booking(self):
        booking = Booking.objects.create(
            user=self.user1,
            car=self.car,
            pickup_location='Bengaluru',
            pickup_date=self.today + timedelta(days=2),
            return_date=self.today + timedelta(days=4),
            total_days=2,
            total_price=Decimal('7000.00'),
            status=Booking.STATUS_PENDING,
        )
        self.client.force_login(self.user2)
        self.assertEqual(self.client.get(reverse('booking_detail', kwargs={'pk': booking.pk})).status_code, 404)
        self.assertEqual(self.client.post(reverse('cancel_booking', kwargs={'pk': booking.pk})).status_code, 404)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.STATUS_PENDING)

    def test_favourite_toggle_and_cancel_booking_releases_dates(self):
        self.client.force_login(self.user1)
        r = self.client.post(
            reverse('toggle_favourite', kwargs={'pk': self.car.pk}),
            HTTP_X_REQUESTED_WITH='fetch',
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['is_favourite'])
        self.assertTrue(Favourite.objects.filter(user=self.user1, car=self.car).exists())

        booking = Booking.objects.create(
            user=self.user1,
            car=self.car,
            pickup_location='Bengaluru',
            pickup_date=self.today + timedelta(days=4),
            return_date=self.today + timedelta(days=6),
            total_days=2,
            total_price=Decimal('7000.00'),
            status=Booking.STATUS_CONFIRMED,
        )
        self.client.post(reverse('cancel_booking', kwargs={'pk': booking.pk}))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.STATUS_CANCELLED)
        self.assertTrue(
            self.car.is_available_for_dates(booking.pickup_date, booking.return_date)
        )

    def test_profile_encrypts_driving_licence(self):
        self.client.force_login(self.user1)
        raw_dl = 'KA0120210045678'
        resp = self.client.post(
            reverse('profile'),
            {
                'full_name': 'Arjun Nair',
                'email': 'arjun@example.com',
                'phone': '9876543210',
                'address': 'MG Road',
                'city': 'Bengaluru',
                'state': 'Karnataka',
                'driving_licence_number': raw_dl,
            },
        )
        self.assertRedirects(resp, reverse('profile'))
        profile = UserProfile.objects.get(user=self.user1)
        self.assertNotIn(raw_dl, profile.driving_licence_encrypted)
        self.assertEqual(profile.get_driving_licence(), raw_dl)
        self.assertEqual(profile.driving_licence_last4, '5678')
        self.assertIn('5678', profile.masked_driving_licence)

    def test_support_ticket_and_admin_overview_permissions(self):
        self.client.force_login(self.user1)
        self.client.post(
            reverse('support'),
            {
                'category': 'Booking Help',
                'subject': 'Pickup timing question',
                'message': 'Can I pick up at 7 AM?',
            },
        )
        self.assertTrue(SupportTicket.objects.filter(user=self.user1).exists())
        # Regular customer cannot access staff admin overview
        self.assertEqual(self.client.get(reverse('admin_overview')).status_code, 302)

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('admin_overview')).status_code, 200)
