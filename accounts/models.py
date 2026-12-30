import secrets
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .security import decrypt_value, encrypt_value, mask_from_last4, mask_licence


INDIAN_CITIES = [
    ('Bengaluru', 'Bengaluru'),
    ('Mumbai', 'Mumbai'),
    ('Delhi NCR', 'Delhi NCR'),
    ('Chennai', 'Chennai'),
    ('Hyderabad', 'Hyderabad'),
    ('Pune', 'Pune'),
    ('Kochi', 'Kochi'),
    ('Jaipur', 'Jaipur'),
    ('Kolkata', 'Kolkata'),
    ('Ahmedabad', 'Ahmedabad'),
]

INDIAN_STATES = [
    ('Andhra Pradesh', 'Andhra Pradesh'),
    ('Delhi', 'Delhi'),
    ('Goa', 'Goa'),
    ('Gujarat', 'Gujarat'),
    ('Haryana', 'Haryana'),
    ('Karnataka', 'Karnataka'),
    ('Kerala', 'Kerala'),
    ('Maharashtra', 'Maharashtra'),
    ('Rajasthan', 'Rajasthan'),
    ('Tamil Nadu', 'Tamil Nadu'),
    ('Telangana', 'Telangana'),
    ('Uttar Pradesh', 'Uttar Pradesh'),
    ('West Bengal', 'West Bengal'),
]


def generate_booking_reference() -> str:
    year = timezone.localdate().year
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    suffix = ''.join(secrets.choice(alphabet) for _ in range(6))
    return f'DRV-{year}-{suffix}'


class Car(models.Model):
    CATEGORY_CHOICES = [
        ('Hatchback', 'Hatchback'),
        ('Sedan', 'Sedan'),
        ('SUV', 'SUV'),
        ('MPV', 'MPV'),
        ('Electric', 'Electric'),
        ('Luxury SUV', 'Luxury SUV'),
    ]

    FUEL_CHOICES = [
        ('Petrol', 'Petrol'),
        ('Diesel', 'Diesel'),
        ('Electric', 'Electric'),
        ('Hybrid', 'Hybrid'),
        ('CNG', 'CNG'),
    ]

    TRANSMISSION_CHOICES = [
        ('Manual', 'Manual'),
        ('Automatic', 'Automatic'),
        ('CVT', 'CVT'),
        ('DCT', 'DCT'),
    ]

    name = models.CharField(max_length=120)
    brand = models.CharField(max_length=80)
    slug = models.SlugField(max_length=150, unique=True, blank=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    model_year = models.PositiveIntegerField(
        validators=[MinValueValidator(2015), MaxValueValidator(2030)]
    )
    fuel_type = models.CharField(max_length=20, choices=FUEL_CHOICES)
    transmission = models.CharField(max_length=20, choices=TRANSMISSION_CHOICES)
    seats = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2), MaxValueValidator(12)]
    )
    price_per_day = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('500.00'))],
        help_text='Daily rental rate in INR (₹).',
    )
    location = models.CharField(max_length=100, db_index=True)
    image = models.ImageField(upload_to='cars/', blank=True, null=True)
    description = models.TextField()
    features = models.TextField(
        blank=True,
        help_text='Comma-separated amenities (e.g., Sunroof, Apple CarPlay, Cruise Control).',
    )
    mileage = models.CharField(max_length=40, blank=True, help_text='e.g., 18.2 km/l or 465 km range')
    luggage_capacity = models.CharField(max_length=30, blank=True, help_text='e.g., 433 L')
    rating = models.DecimalField(
        max_digits=2,
        decimal_places=1,
        default=Decimal('4.7'),
        validators=[MinValueValidator(Decimal('1.0')), MaxValueValidator(Decimal('5.0'))],
    )
    is_available = models.BooleanField(default=True, db_index=True)
    is_recommended = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_available', '-is_recommended', 'price_per_day', 'name']
        indexes = [
            models.Index(fields=['category', 'is_available']),
            models.Index(fields=['location', 'is_available']),
            models.Index(fields=['fuel_type', 'transmission']),
        ]

    def __str__(self) -> str:
        return f'{self.brand} {self.name} ({self.model_year})'

    @property
    def full_name(self) -> str:
        if self.name.lower().startswith(self.brand.lower()):
            return self.name
        return f'{self.brand} {self.name}'

    @property
    def feature_list(self) -> list[str]:
        if not self.features:
            return []
        return [item.strip() for item in self.features.split(',') if item.strip()]

    def has_overlapping_booking(self, pickup_date, return_date, exclude_booking_id=None) -> bool:
        qs = self.bookings.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING],
            pickup_date__lt=return_date,
            return_date__gt=pickup_date,
        )
        if exclude_booking_id:
            qs = qs.exclude(pk=exclude_booking_id)
        return qs.exists()

    def is_available_for_dates(self, pickup_date, return_date, exclude_booking_id=None) -> bool:
        if not self.is_available:
            return False
        if not pickup_date or not return_date or return_date <= pickup_date:
            return False
        return not self.has_overlapping_booking(pickup_date, return_date, exclude_booking_id)

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f'{self.brand}-{self.name}-{self.model_year}')
            slug = base
            counter = 2
            while Car.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{counter}'
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class CarImage(models.Model):
    car = models.ForeignKey(Car, related_name='gallery_images', on_delete=models.CASCADE)
    image = models.ImageField(upload_to='cars/gallery/')
    caption = models.CharField(max_length=120, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self) -> str:
        return f'{self.car.full_name} — {self.caption or f"Photo {self.pk}"}'


class Booking(models.Model):
    STATUS_PENDING = 'Pending'
    STATUS_CONFIRMED = 'Confirmed'
    STATUS_CANCELLED = 'Cancelled'
    STATUS_COMPLETED = 'Completed'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_CONFIRMED, 'Confirmed'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    user = models.ForeignKey(User, related_name='bookings', on_delete=models.CASCADE)
    car = models.ForeignKey(Car, related_name='bookings', on_delete=models.PROTECT)
    booking_reference = models.CharField(max_length=24, unique=True, editable=False, db_index=True)
    pickup_location = models.CharField(max_length=120)
    pickup_date = models.DateField(db_index=True)
    return_date = models.DateField(db_index=True)
    total_days = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    daily_rate_snapshot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )
    notes = models.TextField(blank=True, max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(return_date__gt=models.F('pickup_date')),
                name='booking_return_after_pickup',
            ),
            models.CheckConstraint(
                condition=Q(total_days__gte=1),
                name='booking_total_days_positive',
            ),
            models.CheckConstraint(
                condition=Q(total_price__gte=0),
                name='booking_total_price_non_negative',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['car', 'status', 'pickup_date', 'return_date']),
        ]

    def __str__(self) -> str:
        return f'{self.booking_reference} — {self.car.full_name} ({self.user.username})'

    @property
    def can_cancel(self) -> bool:
        today = timezone.localdate()
        return self.status in {self.STATUS_PENDING, self.STATUS_CONFIRMED} and self.pickup_date >= today

    def recalculate_totals(self):
        if self.pickup_date and self.return_date and self.return_date > self.pickup_date:
            self.total_days = (self.return_date - self.pickup_date).days
            rate = self.daily_rate_snapshot if (self.pk and self.daily_rate_snapshot > 0) else self.car.price_per_day
            self.daily_rate_snapshot = rate
            self.total_price = (rate * self.total_days).quantize(Decimal('0.01'))

    def clean(self):
        super().clean()
        errors = {}
        if self.pickup_date and self.return_date:
            if self.return_date <= self.pickup_date:
                errors['return_date'] = 'Return date must be after the pickup date.'
            elif (self.return_date - self.pickup_date).days > 90:
                errors['return_date'] = 'Maximum single booking duration is 90 days.'

        if self.car_id and not self.pk and not self.car.is_available:
            errors['car'] = 'This vehicle is currently unavailable for booking.'

        if (
            self.car_id
            and self.pickup_date
            and self.return_date
            and self.return_date > self.pickup_date
            and self.status in {self.STATUS_PENDING, self.STATUS_CONFIRMED}
        ):
            if self.car.has_overlapping_booking(self.pickup_date, self.return_date, exclude_booking_id=self.pk):
                errors['pickup_date'] = (
                    'This vehicle is already reserved for overlapping dates. Please choose different dates.'
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            ref = generate_booking_reference()
            while Booking.objects.filter(booking_reference=ref).exists():
                ref = generate_booking_reference()
            self.booking_reference = ref
        if self.car_id and self.pickup_date and self.return_date and self.return_date > self.pickup_date:
            self.recalculate_totals()
        super().save(*args, **kwargs)


class UserProfile(models.Model):
    user = models.OneToOneField(User, related_name='profile', on_delete=models.CASCADE)
    full_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True, null=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    # Stored encrypted with Fernet; never stored in plaintext.
    driving_licence_encrypted = models.TextField(blank=True, editable=False)
    driving_licence_last4 = models.CharField(max_length=4, blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self) -> str:
        return self.full_name or self.user.get_full_name() or self.user.username

    @property
    def display_name(self) -> str:
        return self.full_name.strip() or self.user.get_full_name().strip() or self.user.username

    @property
    def has_driving_licence(self) -> bool:
        return bool(self.driving_licence_encrypted)

    @property
    def masked_driving_licence(self) -> str:
        decrypted = self.get_driving_licence()
        if decrypted:
            return mask_licence(decrypted)
        return mask_from_last4(self.driving_licence_last4)

    def set_driving_licence(self, raw_number: str):
        cleaned = (raw_number or '').strip().upper().replace(' ', '')
        if not cleaned:
            self.driving_licence_encrypted = ''
            self.driving_licence_last4 = ''
            return
        self.driving_licence_encrypted = encrypt_value(cleaned)
        self.driving_licence_last4 = cleaned[-4:]

    def get_driving_licence(self) -> str:
        if not self.driving_licence_encrypted:
            return ''
        return decrypt_value(self.driving_licence_encrypted)


class Favourite(models.Model):
    user = models.ForeignKey(User, related_name='favourites', on_delete=models.CASCADE)
    car = models.ForeignKey(Car, related_name='favourited_by', on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['user', 'car'], name='unique_user_car_favourite'),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} ♥ {self.car.full_name}'


class SupportTicket(models.Model):
    CATEGORY_CHOICES = [
        ('Booking Help', 'Booking Help'),
        ('Payment & Billing', 'Payment & Billing'),
        ('Roadside Assistance', 'Roadside Assistance'),
        ('Vehicle Issue', 'Vehicle Issue'),
        ('Account & Profile', 'Account & Profile'),
        ('General', 'General'),
    ]

    STATUS_OPEN = 'Open'
    STATUS_IN_PROGRESS = 'In Progress'
    STATUS_RESOLVED = 'Resolved'

    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_RESOLVED, 'Resolved'),
    ]

    user = models.ForeignKey(User, related_name='support_tickets', on_delete=models.CASCADE)
    subject = models.CharField(max_length=160)
    category = models.CharField(max_length=40, choices=CATEGORY_CHOICES, default='Booking Help')
    booking_reference = models.CharField(max_length=24, blank=True)
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'#{self.pk} {self.subject} ({self.status})'


class Notification(models.Model):
    user = models.ForeignKey(User, related_name='notifications', on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    message = models.TextField(max_length=400)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.user.username}: {self.title}'
