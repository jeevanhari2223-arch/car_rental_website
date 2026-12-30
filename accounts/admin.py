from django.contrib import admin, messages
from django.db.models import Count, Sum
from django.utils.html import format_html

from .models import (
    Booking,
    Car,
    CarImage,
    Favourite,
    Notification,
    SupportTicket,
    UserProfile,
)

# Brand Django Admin for DriveGo
admin.site.site_header = 'DriveGo Administration'
admin.site.site_title = 'DriveGo Admin Portal'
admin.site.index_title = 'Fleet, Bookings & Customer Management'


class CarImageInline(admin.TabularInline):
    model = CarImage
    extra = 1
    fields = ('image', 'caption', 'sort_order')


@admin.register(Car)
class CarAdmin(admin.ModelAdmin):
    list_display = (
        'thumbnail',
        'full_name',
        'category',
        'fuel_type',
        'transmission',
        'seats',
        'price_per_day',
        'location',
        'is_available',
        'is_recommended',
    )
    list_display_links = ('thumbnail', 'full_name')
    list_filter = ('category', 'fuel_type', 'transmission', 'location', 'is_available', 'is_recommended')
    list_editable = ('price_per_day', 'is_available', 'is_recommended')
    search_fields = ('name', 'brand', 'location', 'description')
    prepopulated_fields = {'slug': ('brand', 'name', 'model_year')}
    inlines = [CarImageInline]
    actions = ('mark_available', 'mark_unavailable', 'mark_recommended')

    fieldsets = (
        (
            'Vehicle Identity',
            {
                'fields': ('brand', 'name', 'slug', 'category', 'model_year', 'image'),
            },
        ),
        (
            'Specifications',
            {
                'fields': ('fuel_type', 'transmission', 'seats', 'mileage', 'luggage_capacity', 'rating'),
            },
        ),
        (
            'Pricing & Availability',
            {
                'fields': ('price_per_day', 'location', 'is_available', 'is_recommended'),
            },
        ),
        (
            'Description & Amenities',
            {
                'fields': ('description', 'features'),
            },
        ),
    )

    @admin.display(description='Photo')
    def thumbnail(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:64px;height:40px;object-fit:cover;border-radius:6px;" />',
                obj.image.url,
            )
        return '—'

    @admin.action(description='Mark selected vehicles as available')
    def mark_available(self, request, queryset):
        updated = queryset.update(is_available=True)
        self.message_user(request, f'{updated} vehicle(s) marked available.', messages.SUCCESS)

    @admin.action(description='Mark selected vehicles as unavailable')
    def mark_unavailable(self, request, queryset):
        updated = queryset.update(is_available=False)
        self.message_user(request, f'{updated} vehicle(s) marked unavailable.', messages.WARNING)

    @admin.action(description='Feature selected vehicles as recommended')
    def mark_recommended(self, request, queryset):
        updated = queryset.update(is_recommended=True)
        self.message_user(request, f'{updated} vehicle(s) marked recommended.', messages.SUCCESS)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    change_list_template = 'admin/accounts/booking/change_list.html'
    list_display = (
        'booking_reference',
        'user',
        'car',
        'pickup_location',
        'pickup_date',
        'return_date',
        'total_days',
        'formatted_total',
        'status_badge',
        'created_at',
    )
    list_filter = ('status', 'pickup_location', 'pickup_date', 'created_at')
    search_fields = ('booking_reference', 'user__username', 'user__email', 'car__name', 'car__brand')
    readonly_fields = ('booking_reference', 'total_days', 'daily_rate_snapshot', 'total_price', 'created_at', 'updated_at')
    date_hierarchy = 'pickup_date'
    actions = ('confirm_bookings', 'cancel_bookings', 'complete_bookings')

    @admin.display(description='Total (INR)', ordering='total_price')
    def formatted_total(self, obj):
        return f'₹{obj.total_price:,.0f}'

    @admin.display(description='Status', ordering='status')
    def status_badge(self, obj):
        colors = {
            'Confirmed': ('#dcfce7', '#15803d'),
            'Pending': ('#fef3c7', '#b45309'),
            'Cancelled': ('#fee2e2', '#b91c1c'),
            'Completed': ('#dbeafe', '#1d4ed8'),
        }
        bg, fg = colors.get(obj.status, ('#f1f5f9', '#475569'))
        return format_html(
            '<span style="background:{};color:{};padding:3px 10px;border-radius:999px;font-weight:600;font-size:12px;">{}</span>',
            bg,
            fg,
            obj.status,
        )

    def changelist_view(self, request, extra_context=None):
        qs = Booking.objects.all()
        stats = {
            'total_bookings': qs.count(),
            'pending_count': qs.filter(status=Booking.STATUS_PENDING).count(),
            'confirmed_count': qs.filter(status=Booking.STATUS_CONFIRMED).count(),
            'completed_count': qs.filter(status=Booking.STATUS_COMPLETED).count(),
            'cancelled_count': qs.filter(status=Booking.STATUS_CANCELLED).count(),
            'revenue': qs.filter(
                status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_COMPLETED]
            ).aggregate(total=Sum('total_price'))['total']
            or 0,
            'by_status': qs.values('status').annotate(count=Count('id')),
        }
        extra_context = extra_context or {}
        extra_context['booking_stats'] = stats
        return super().changelist_view(request, extra_context=extra_context)

    def _bulk_transition(self, request, queryset, new_status, label):
        updated = 0
        for booking in queryset:
            if booking.status != new_status:
                booking.status = new_status
                booking.save()
                updated += 1
        self.message_user(request, f'{updated} booking(s) marked as {label}.', messages.SUCCESS)

    @admin.action(description='Confirm selected bookings')
    def confirm_bookings(self, request, queryset):
        self._bulk_transition(request, queryset, Booking.STATUS_CONFIRMED, 'Confirmed')

    @admin.action(description='Cancel selected bookings')
    def cancel_bookings(self, request, queryset):
        self._bulk_transition(request, queryset, Booking.STATUS_CANCELLED, 'Cancelled')

    @admin.action(description='Mark selected bookings as Completed')
    def complete_bookings(self, request, queryset):
        self._bulk_transition(request, queryset, Booking.STATUS_COMPLETED, 'Completed')


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'phone', 'city', 'state', 'masked_licence_display', 'updated_at')
    search_fields = ('user__username', 'user__email', 'full_name', 'phone', 'city')
    readonly_fields = ('masked_licence_display', 'updated_at')
    exclude = ('driving_licence_encrypted', 'driving_licence_last4')

    @admin.display(description='Driving Licence (Masked)')
    def masked_licence_display(self, obj):
        return obj.masked_driving_licence or 'Not provided'


@admin.register(Favourite)
class FavouriteAdmin(admin.ModelAdmin):
    list_display = ('user', 'car', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('user__username', 'car__name', 'car__brand')


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('id', 'subject', 'user', 'category', 'booking_reference', 'status', 'created_at')
    list_filter = ('status', 'category', 'created_at')
    list_editable = ('status',)
    search_fields = ('subject', 'user__username', 'booking_reference', 'message')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('user__username', 'title', 'message')
