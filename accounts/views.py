from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import BookingForm, SupportTicketForm, UserProfileForm
from .models import (
    INDIAN_CITIES,
    Booking,
    Car,
    Favourite,
    Notification,
    SupportTicket,
    UserProfile,
)


def _parse_iso_date(raw: str):
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def _user_favourite_ids(user) -> set[int]:
    if not user.is_authenticated:
        return set()
    return set(Favourite.objects.filter(user=user).values_list('car_id', flat=True))


def _filter_cars_for_dates(qs, pickup_date, return_date):
    """Exclude cars that already have an overlapping Pending/Confirmed booking."""
    if pickup_date and return_date and return_date > pickup_date:
        busy_car_ids = (
            Booking.objects.filter(
                status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING],
                pickup_date__lt=return_date,
                return_date__gt=pickup_date,
            )
            .values_list('car_id', flat=True)
            .distinct()
        )
        qs = qs.filter(is_available=True).exclude(id__in=busy_car_ids)
    return qs


# ---------------------------------------------------------------------------
# Authentication (preserved & enhanced without breaking existing flows)
# ---------------------------------------------------------------------------

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not username or not email or not password:
            messages.error(request, 'Please fill in all required fields.')
            return redirect('register')

        if len(username) < 3:
            messages.error(request, 'Username must be at least 3 characters long.')
            return redirect('register')

        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return redirect('register')

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, 'Username already exists.')
            return redirect('register')

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'Email already registered.')
            return redirect('register')

        try:
            temp_user = User(username=username, email=email)
            validate_password(password, user=temp_user)
        except ValidationError as exc:
            for err in exc.messages:
                messages.error(request, err)
            return redirect('register')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
        )
        if full_name:
            parts = full_name.split(' ', 1)
            user.first_name = parts[0]
            user.last_name = parts[1] if len(parts) > 1 else ''
            user.save(update_fields=['first_name', 'last_name'])
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.full_name = full_name
            profile.save(update_fields=['full_name'])

        messages.success(request, 'Registration successful! Please sign in to continue.')
        return redirect('login')

    return render(request, 'accounts/register.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        next_url = request.POST.get('next', '')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect('dashboard')

        messages.error(request, 'Invalid username or password.')
        return redirect('login')

    return render(request, 'accounts/login.html', {'next': request.GET.get('next', '')})


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out safely.')
    return redirect('login')


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@login_required(login_url='login')
def dashboard_view(request):
    fav_ids = _user_favourite_ids(request.user)
    today = timezone.localdate()

    available_cars = Car.objects.filter(is_available=True).order_by('price_per_day', 'name')[:6]
    recommended_cars = Car.objects.filter(is_available=True, is_recommended=True)[:4]
    if recommended_cars.count() < 4:
        recommended_cars = Car.objects.filter(is_available=True).order_by('-rating', 'price_per_day')[:4]

    user_bookings = Booking.objects.filter(user=request.user)
    active_bookings_count = user_bookings.filter(
        status__in=[Booking.STATUS_PENDING, Booking.STATUS_CONFIRMED],
        return_date__gte=today,
    ).count()
    total_bookings_count = user_bookings.count()
    total_spent = (
        user_bookings.filter(status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_COMPLETED]).aggregate(
            total=Sum('total_price')
        )['total']
        or Decimal('0.00')
    )
    upcoming_booking = (
        user_bookings.select_related('car')
        .filter(status__in=[Booking.STATUS_PENDING, Booking.STATUS_CONFIRMED], return_date__gte=today)
        .order_by('pickup_date')
        .first()
    )

    locations = sorted(
        set(Car.objects.values_list('location', flat=True)) | {city for city, _ in INDIAN_CITIES}
    )

    context = {
        'page_title': 'Dashboard',
        'active_nav': 'dashboard',
        'available_cars': available_cars,
        'recommended_cars': recommended_cars,
        'favourite_ids': fav_ids,
        'locations': locations,
        'today_iso': today.isoformat(),
        'tomorrow_iso': (today + timezone.timedelta(days=1)).isoformat(),
        'stats': {
            'active_bookings': active_bookings_count,
            'total_bookings': total_bookings_count,
            'saved_cars': len(fav_ids),
            'available_fleet': Car.objects.filter(is_available=True).count(),
            'total_spent': total_spent,
        },
        'upcoming_booking': upcoming_booking,
    }
    return render(request, 'accounts/dashboard.html', context)


# ---------------------------------------------------------------------------
# Car Listings & Car Details
# ---------------------------------------------------------------------------

@login_required(login_url='login')
def car_list_view(request):
    today = timezone.localdate()
    qs = Car.objects.all()

    query = request.GET.get('q', '').strip()
    location = request.GET.get('location', '').strip()
    category = request.GET.get('category', '').strip()
    fuel_type = request.GET.get('fuel_type', '').strip()
    transmission = request.GET.get('transmission', '').strip()
    seats = request.GET.get('seats', '').strip()
    max_price = request.GET.get('max_price', '').strip()
    available_only = request.GET.get('available', '').strip()
    sort_by = request.GET.get('sort', 'recommended').strip()
    pickup_raw = request.GET.get('pickup_date', '').strip()
    return_raw = request.GET.get('return_date', '').strip()

    pickup_date = _parse_iso_date(pickup_raw)
    return_date = _parse_iso_date(return_raw)
    date_error = ''

    if pickup_raw or return_raw:
        if not pickup_date or not return_date:
            date_error = 'Please choose both pickup and return dates to check availability.'
        elif pickup_date < today:
            date_error = 'Pickup date cannot be in the past.'
        elif return_date <= pickup_date:
            date_error = 'Return date must be after pickup date.'
        else:
            qs = _filter_cars_for_dates(qs, pickup_date, return_date)

    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(brand__icontains=query)
            | Q(category__icontains=query)
            | Q(location__icontains=query)
            | Q(features__icontains=query)
        )
    if location:
        qs = qs.filter(location__iexact=location)
    if category:
        qs = qs.filter(category__iexact=category)
    if fuel_type:
        qs = qs.filter(fuel_type__iexact=fuel_type)
    if transmission:
        qs = qs.filter(transmission__iexact=transmission)
    if seats.isdigit():
        qs = qs.filter(seats__gte=int(seats))
    if max_price.isdigit():
        qs = qs.filter(price_per_day__lte=Decimal(max_price))
    if available_only == '1':
        qs = qs.filter(is_available=True)

    sort_map = {
        'recommended': ['-is_available', '-is_recommended', '-rating', 'price_per_day'],
        'price_asc': ['-is_available', 'price_per_day', 'name'],
        'price_desc': ['-is_available', '-price_per_day', 'name'],
        'newest': ['-is_available', '-model_year', '-rating'],
        'rating': ['-is_available', '-rating', 'price_per_day'],
    }
    qs = qs.order_by(*sort_map.get(sort_by, sort_map['recommended']))

    paginator = Paginator(qs, 9)
    page_obj = paginator.get_page(request.GET.get('page'))

    locations = sorted(
        set(Car.objects.values_list('location', flat=True)) | {city for city, _ in INDIAN_CITIES}
    )

    rental_days = None
    if pickup_date and return_date and return_date > pickup_date and not date_error:
        rental_days = (return_date - pickup_date).days

    context = {
        'page_title': 'Explore Cars',
        'active_nav': 'cars',
        'cars': page_obj,
        'page_obj': page_obj,
        'total_results': qs.count(),
        'favourite_ids': _user_favourite_ids(request.user),
        'locations': locations,
        'categories': [c for c, _ in Car.CATEGORY_CHOICES],
        'fuel_types': [f for f, _ in Car.FUEL_CHOICES],
        'transmissions': [t for t, _ in Car.TRANSMISSION_CHOICES],
        'filters': {
            'q': query,
            'location': location,
            'category': category,
            'fuel_type': fuel_type,
            'transmission': transmission,
            'seats': seats,
            'max_price': max_price,
            'available': available_only,
            'sort': sort_by,
            'pickup_date': pickup_raw,
            'return_date': return_raw,
        },
        'rental_days': rental_days,
        'date_error': date_error,
        'today_iso': today.isoformat(),
    }
    return render(request, 'accounts/car_list.html', context)


@login_required(login_url='login')
def car_detail_view(request, pk):
    car = get_object_or_404(Car, pk=pk)
    gallery = list(car.gallery_images.all())
    today = timezone.localdate()

    # Non-PII upcoming reserved windows so customers can pick free dates easily.
    reserved_ranges = list(
        car.bookings.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING],
            return_date__gte=today,
        )
        .order_by('pickup_date')
        .values('pickup_date', 'return_date', 'status')[:6]
    )

    similar_cars = (
        Car.objects.filter(is_available=True)
        .exclude(pk=car.pk)
        .filter(Q(category=car.category) | Q(location=car.location))
        .distinct()[:3]
    )

    is_favourite = Favourite.objects.filter(user=request.user, car=car).exists()
    prefill_pickup = request.GET.get('pickup_date', today.isoformat())
    prefill_return = request.GET.get('return_date', (today + timezone.timedelta(days=2)).isoformat())
    prefill_location = request.GET.get('location', car.location)

    context = {
        'page_title': car.full_name,
        'active_nav': 'cars',
        'car': car,
        'gallery': gallery,
        'reserved_ranges': reserved_ranges,
        'similar_cars': similar_cars,
        'favourite_ids': _user_favourite_ids(request.user),
        'is_favourite': is_favourite,
        'prefill_pickup': prefill_pickup,
        'prefill_return': prefill_return,
        'prefill_location': prefill_location,
        'today_iso': today.isoformat(),
    }
    return render(request, 'accounts/car_detail.html', context)


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------

@login_required(login_url='login')
def book_car_view(request, pk):
    car = get_object_or_404(Car, pk=pk)
    today = timezone.localdate()

    if request.method == 'POST':
        with transaction.atomic():
            # Lock the vehicle row to prevent concurrent overlapping double-bookings.
            locked_car = Car.objects.select_for_update().get(pk=car.pk)
            form = BookingForm(request.POST, car=locked_car)
            if form.is_valid():
                booking = form.save(commit=False)
                booking.user = request.user
                booking.car = locked_car
                booking.status = Booking.STATUS_PENDING
                booking.daily_rate_snapshot = locked_car.price_per_day
                booking.total_days = (booking.return_date - booking.pickup_date).days
                booking.total_price = (locked_car.price_per_day * booking.total_days).quantize(
                    Decimal('0.01')
                )
                booking.full_clean()
                booking.save()

                Notification.objects.create(
                    user=request.user,
                    title='Booking Request Received',
                    message=(
                        f'Your booking {booking.booking_reference} for {locked_car.full_name} '
                        f'({booking.pickup_date:%d %b} – {booking.return_date:%d %b}) is pending confirmation.'
                    ),
                    link=reverse('booking_detail', kwargs={'pk': booking.pk}),
                )

                messages.success(
                    request,
                    f'Booking {booking.booking_reference} created! Total: ₹{booking.total_price:,.0f} for {booking.total_days} day(s).',
                )
                return redirect('booking_detail', pk=booking.pk)
    else:
        initial_pickup = _parse_iso_date(request.GET.get('pickup_date', '')) or today
        if initial_pickup < today:
            initial_pickup = today
        initial_return = _parse_iso_date(request.GET.get('return_date', '')) or (
            initial_pickup + timezone.timedelta(days=2)
        )
        if initial_return <= initial_pickup:
            initial_return = initial_pickup + timezone.timedelta(days=1)

        initial = {
            'pickup_location': request.GET.get('location') or car.location,
            'pickup_date': initial_pickup,
            'return_date': initial_return,
        }
        form = BookingForm(initial=initial, car=car)

    reserved_ranges = list(
        car.bookings.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_PENDING],
            return_date__gte=today,
        )
        .order_by('pickup_date')
        .values('pickup_date', 'return_date', 'status')[:6]
    )

    context = {
        'page_title': f'Book {car.full_name}',
        'active_nav': 'cars',
        'car': car,
        'form': form,
        'reserved_ranges': reserved_ranges,
        'today_iso': today.isoformat(),
    }
    return render(request, 'accounts/booking.html', context)


@login_required(login_url='login')
def check_availability_api(request, pk):
    car = get_object_or_404(Car, pk=pk)
    pickup_date = _parse_iso_date(request.GET.get('pickup_date', ''))
    return_date = _parse_iso_date(request.GET.get('return_date', ''))
    today = timezone.localdate()

    if not car.is_available:
        return JsonResponse(
            {'available': False, 'message': 'This vehicle is currently unavailable.'},
            status=200,
        )
    if not pickup_date or not return_date:
        return JsonResponse(
            {'available': False, 'message': 'Select both pickup and return dates.'},
            status=200,
        )
    if pickup_date < today:
        return JsonResponse(
            {'available': False, 'message': 'Pickup date cannot be in the past.'},
            status=200,
        )
    if return_date <= pickup_date:
        return JsonResponse(
            {'available': False, 'message': 'Return date must be after pickup date.'},
            status=200,
        )

    days = (return_date - pickup_date).days
    if days > 90:
        return JsonResponse(
            {'available': False, 'message': 'Maximum booking duration is 90 days.'},
            status=200,
        )

    if car.has_overlapping_booking(pickup_date, return_date):
        return JsonResponse(
            {
                'available': False,
                'days': days,
                'message': 'Already booked for overlapping dates. Pick another window.',
            },
            status=200,
        )

    total = (car.price_per_day * days).quantize(Decimal('0.01'))
    return JsonResponse(
        {
            'available': True,
            'days': days,
            'price_per_day': float(car.price_per_day),
            'total_price': float(total),
            'message': f'Available for {days} day{"s" if days != 1 else ""}!',
        }
    )


@login_required(login_url='login')
def my_bookings_view(request):
    status_filter = request.GET.get('status', '').strip()
    qs = Booking.objects.filter(user=request.user).select_related('car')

    valid_statuses = {choice for choice, _ in Booking.STATUS_CHOICES}
    if status_filter in valid_statuses:
        qs = qs.filter(status=status_filter)
    else:
        status_filter = ''

    counts_raw = Booking.objects.filter(user=request.user).values('status').annotate(count=Count('id'))
    counts = {item['status']: item['count'] for item in counts_raw}
    total_all = sum(counts.values())

    paginator = Paginator(qs, 8)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_title': 'My Bookings',
        'active_nav': 'bookings',
        'bookings': page_obj,
        'page_obj': page_obj,
        'status_filter': status_filter,
        'status_counts': {
            'all': total_all,
            'Pending': counts.get(Booking.STATUS_PENDING, 0),
            'Confirmed': counts.get(Booking.STATUS_CONFIRMED, 0),
            'Completed': counts.get(Booking.STATUS_COMPLETED, 0),
            'Cancelled': counts.get(Booking.STATUS_CANCELLED, 0),
        },
    }
    return render(request, 'accounts/my_bookings.html', context)


@login_required(login_url='login')
def booking_detail_view(request, pk):
    booking = get_object_or_404(
        Booking.objects.select_related('car', 'user'),
        pk=pk,
        user=request.user,
    )
    context = {
        'page_title': f'Booking {booking.booking_reference}',
        'active_nav': 'bookings',
        'booking': booking,
    }
    return render(request, 'accounts/booking_detail.html', context)


@login_required(login_url='login')
@require_POST
def cancel_booking_view(request, pk):
    with transaction.atomic():
        booking = get_object_or_404(
            Booking.objects.select_for_update().select_related('car'),
            pk=pk,
            user=request.user,
        )
        if not booking.can_cancel:
            messages.error(request, 'This booking can no longer be cancelled.')
            return redirect('booking_detail', pk=booking.pk)

        booking.status = Booking.STATUS_CANCELLED
        booking.save(update_fields=['status', 'updated_at'])

    messages.success(
        request,
        f'Booking {booking.booking_reference} has been cancelled and the dates have been released.',
    )
    next_page = request.POST.get('next', '')
    if next_page and url_has_allowed_host_and_scheme(next_page, allowed_hosts={request.get_host()}):
        return redirect(next_page)
    return redirect('my_bookings')


# ---------------------------------------------------------------------------
# Favourites
# ---------------------------------------------------------------------------

@login_required(login_url='login')
def favourites_view(request):
    favourites = (
        Favourite.objects.filter(user=request.user)
        .select_related('car')
        .order_by('-created_at')
    )
    cars = [fav.car for fav in favourites]
    context = {
        'page_title': 'Saved Cars',
        'active_nav': 'favourites',
        'cars': cars,
        'favourite_ids': {car.id for car in cars},
    }
    return render(request, 'accounts/favourites.html', context)


@login_required(login_url='login')
@require_POST
def toggle_favourite_view(request, pk):
    car = get_object_or_404(Car, pk=pk)
    fav, created = Favourite.objects.get_or_create(user=request.user, car=car)
    if not created:
        fav.delete()
        is_fav = False
        msg = f'Removed {car.full_name} from your favourites.'
    else:
        is_fav = True
        msg = f'Saved {car.full_name} to your favourites.'

    if request.headers.get('X-Requested-With') == 'fetch':
        return JsonResponse(
            {
                'is_favourite': is_fav,
                'count': Favourite.objects.filter(user=request.user).count(),
                'message': msg,
            }
        )

    messages.info(request, msg)
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or reverse('dashboard')
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('dashboard')


# ---------------------------------------------------------------------------
# Profile, Support & Notifications
# ---------------------------------------------------------------------------

@login_required(login_url='login')
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'full_name': request.user.get_full_name() or request.user.username},
    )

    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your DriveGo profile has been updated securely.')
            return redirect('profile')
    else:
        form = UserProfileForm(instance=profile, user=request.user)

    booking_count = Booking.objects.filter(user=request.user).count()
    completed_count = Booking.objects.filter(
        user=request.user, status=Booking.STATUS_COMPLETED
    ).count()

    context = {
        'page_title': 'My Profile',
        'active_nav': 'profile',
        'form': form,
        'profile': profile,
        'booking_count': booking_count,
        'completed_count': completed_count,
    }
    return render(request, 'accounts/profile.html', context)


@login_required(login_url='login')
def support_view(request):
    if request.method == 'POST':
        form = SupportTicketForm(request.POST)
        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.user = request.user
            ticket.save()
            Notification.objects.create(
                user=request.user,
                title='Support Ticket Created',
                message=f'We received ticket #{ticket.pk}: {ticket.subject}. Our team will reply shortly.',
                link=reverse('support'),
            )
            messages.success(request, f'Support ticket #{ticket.pk} submitted. We will get back to you soon.')
            return redirect('support')
    else:
        form = SupportTicketForm()

    tickets = SupportTicket.objects.filter(user=request.user)[:10]
    faqs = [
        (
            'What documents do I need to pick up a car?',
            'Carry a valid original Indian driving licence and a government photo ID (Aadhaar / Passport / Voter ID) matching your DriveGo profile.',
        ),
        (
            'How is the rental price calculated?',
            'Total rental amount equals the number of rental days multiplied by the vehicle’s daily INR rate. Prices are always computed securely on the server at confirmation.',
        ),
        (
            'Can I cancel my booking?',
            'Yes. Pending and upcoming Confirmed bookings can be cancelled directly from My Bookings before the pickup date, which immediately releases the vehicle.',
        ),
        (
            'Is 24×7 roadside assistance included?',
            'Every DriveGo trip includes pan-India roadside assistance. Call our 24×7 helpline or raise an urgent ticket under Roadside Assistance.',
        ),
    ]

    context = {
        'page_title': 'Support & Help Center',
        'active_nav': 'support',
        'form': form,
        'tickets': tickets,
        'faqs': faqs,
    }
    return render(request, 'accounts/support.html', context)


@login_required(login_url='login')
@require_POST
def mark_notifications_read_view(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    if request.headers.get('X-Requested-With') == 'fetch':
        return JsonResponse({'ok': True, 'unread_count': 0})
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or reverse('dashboard')
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('dashboard')


# ---------------------------------------------------------------------------
# Staff Admin Overview (custom UI alongside Django Admin)
# ---------------------------------------------------------------------------

@staff_member_required(login_url='login')
def admin_overview_view(request):
    bookings_qs = Booking.objects.select_related('car', 'user')
    cars_qs = Car.objects.all()

    total_revenue = (
        bookings_qs.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_COMPLETED]
        ).aggregate(total=Sum('total_price'))['total']
        or Decimal('0.00')
    )
    status_breakdown = {
        item['status']: item['count']
        for item in bookings_qs.values('status').annotate(count=Count('id'))
    }

    context = {
        'page_title': 'Fleet & Booking Control',
        'active_nav': 'admin_overview',
        'stats': {
            'total_cars': cars_qs.count(),
            'available_cars': cars_qs.filter(is_available=True).count(),
            'total_customers': User.objects.filter(is_staff=False).count(),
            'total_bookings': bookings_qs.count(),
            'pending_bookings': status_breakdown.get(Booking.STATUS_PENDING, 0),
            'confirmed_bookings': status_breakdown.get(Booking.STATUS_CONFIRMED, 0),
            'completed_bookings': status_breakdown.get(Booking.STATUS_COMPLETED, 0),
            'cancelled_bookings': status_breakdown.get(Booking.STATUS_CANCELLED, 0),
            'total_revenue': total_revenue,
            'open_tickets': SupportTicket.objects.filter(status=SupportTicket.STATUS_OPEN).count(),
        },
        'recent_bookings': bookings_qs[:12],
        'top_cars': (
            Car.objects.annotate(booking_count=Count('bookings'))
            .order_by('-booking_count', '-rating')[:5]
        ),
    }
    return render(request, 'accounts/admin_overview.html', context)


@staff_member_required(login_url='login')
@require_POST
def admin_update_booking_status_view(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    new_status = request.POST.get('status', '')
    valid_statuses = {c for c, _ in Booking.STATUS_CHOICES}
    if new_status not in valid_statuses:
        messages.error(request, 'Invalid booking status.')
        return redirect('admin_overview')

    booking.status = new_status
    booking.save()
    messages.success(request, f'Booking {booking.booking_reference} updated to {new_status}.')
    return redirect('admin_overview')
from django.contrib.auth import logout
from django.shortcuts import redirect

def logout_view(request):
    if request.method == 'POST':
        logout(request)
        return redirect('login')

    return redirect('dashboard')