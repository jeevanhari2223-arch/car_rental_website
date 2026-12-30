from django.contrib.auth.models import User
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Booking, Notification, UserProfile


@receiver(post_save, sender=User)
def create_or_ensure_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(
            user=instance,
            defaults={'full_name': instance.get_full_name() or instance.username},
        )
        Notification.objects.create(
            user=instance,
            title='Welcome to DriveGo!',
            message='Your account is ready. Complete your profile and book your first drive across India.',
            link='/profile/',
        )


@receiver(pre_save, sender=Booking)
def track_booking_status_change(sender, instance, **kwargs):
    if not instance.pk:
        instance._previous_status = None
        return
    try:
        instance._previous_status = Booking.objects.only('status').get(pk=instance.pk).status
    except Booking.DoesNotExist:
        instance._previous_status = None


@receiver(post_save, sender=Booking)
def notify_on_booking_status_change(sender, instance, created, **kwargs):
    if created:
        return
    prev = getattr(instance, '_previous_status', None)
    if prev and prev != instance.status:
        Notification.objects.create(
            user=instance.user,
            title=f'Booking {instance.status}',
            message=f'Your booking {instance.booking_reference} for {instance.car.full_name} is now {instance.status}.',
            link=f'/bookings/{instance.pk}/',
        )
