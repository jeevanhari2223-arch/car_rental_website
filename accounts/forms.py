import re

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import INDIAN_CITIES, INDIAN_STATES, Booking, SupportTicket, UserProfile


ALLOWED_IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB


class BookingForm(forms.ModelForm):
    pickup_location = forms.ChoiceField(
        choices=[('', 'Select pickup city')] + INDIAN_CITIES,
        widget=forms.Select(attrs={'class': 'form-control', 'id': 'id_pickup_location'}),
    )
    pickup_date = forms.DateField(
        widget=forms.DateInput(
            attrs={'type': 'date', 'class': 'form-control', 'id': 'id_pickup_date'}
        )
    )
    return_date = forms.DateField(
        widget=forms.DateInput(
            attrs={'type': 'date', 'class': 'form-control', 'id': 'id_return_date'}
        )
    )
    notes = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional: flight number, child seat request, or preferred pickup time...',
            }
        ),
    )

    class Meta:
        model = Booking
        # Explicitly exclude price, total_days, status, user, car so browser cannot spoof them.
        fields = ['pickup_location', 'pickup_date', 'return_date', 'notes']

    def __init__(self, *args, car=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.car = car
        today_str = timezone.localdate().isoformat()
        self.fields['pickup_date'].widget.attrs['min'] = today_str
        self.fields['return_date'].widget.attrs['min'] = today_str

        # Allow car's specific hub city if not already in the preset list.
        if car and car.location:
            existing = {value for value, _ in self.fields['pickup_location'].choices}
            if car.location not in existing:
                self.fields['pickup_location'].choices = [
                    ('', 'Select pickup city'),
                    (car.location, car.location),
                ] + INDIAN_CITIES

    def clean_pickup_date(self):
        pickup_date = self.cleaned_data['pickup_date']
        if pickup_date < timezone.localdate():
            raise ValidationError('Pickup date cannot be in the past.')
        return pickup_date

    def clean(self):
        cleaned = super().clean()
        pickup_date = cleaned.get('pickup_date')
        return_date = cleaned.get('return_date')

        if pickup_date and return_date:
            if return_date <= pickup_date:
                self.add_error('return_date', 'Return date must be at least 1 day after pickup date.')
            elif (return_date - pickup_date).days > 90:
                self.add_error('return_date', 'Maximum booking duration is 90 days.')

        if self.car is not None:
            if not self.car.is_available:
                raise ValidationError('This vehicle is currently unavailable for booking.')
            if pickup_date and return_date and return_date > pickup_date:
                if self.car.has_overlapping_booking(pickup_date, return_date):
                    raise ValidationError(
                        'This vehicle is already booked for the selected dates. '
                        'Please choose different dates or browse another car.'
                    )

        return cleaned


class UserProfileForm(forms.ModelForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
    )
    driving_licence_number = forms.CharField(
        required=False,
        max_length=25,
        label='Driving Licence Number',
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Leave blank to keep existing (e.g., KA0120200012345)',
                'autocomplete': 'off',
            }
        ),
        help_text='Encrypted securely before saving. Displayed masked for privacy.',
    )
    clear_licence = forms.BooleanField(
        required=False,
        label='Remove saved driving licence',
    )
    state = forms.ChoiceField(
        required=False,
        choices=[('', 'Select state')] + INDIAN_STATES,
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = UserProfile
        fields = ['full_name', 'phone', 'profile_picture', 'address', 'city', 'state']
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Full name'}),
            'phone': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': '+91 98765 43210'}
            ),
            'profile_picture': forms.FileInput(
                attrs={'class': 'form-control', 'accept': 'image/jpeg,image/png,image/webp'}
            ),
            'address': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'House / flat number, street, locality',
                }
            ),
            'city': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Bengaluru'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['email'].initial = user.email

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if self.user:
            from django.contrib.auth.models import User

            if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
                raise ValidationError('This email address is already linked to another account.')
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            return ''
        digits = re.sub(r'\D', '', phone)
        if digits.startswith('91') and len(digits) == 12:
            digits = digits[2:]
        if len(digits) != 10 or digits[0] not in '6789':
            raise ValidationError('Enter a valid 10-digit Indian mobile number (with optional +91).')
        return f'+91 {digits[:5]} {digits[5:]}'

    def clean_driving_licence_number(self):
        value = self.cleaned_data.get('driving_licence_number', '').strip().upper()
        value = re.sub(r'[\s-]+', '', value)
        if not value:
            return ''
        if not re.match(r'^[A-Z]{2}[0-9A-Z]{8,16}$', value):
            raise ValidationError(
                'Enter a valid Indian driving licence number (e.g., KA0120200012345).'
            )
        return value

    def clean_profile_picture(self):
        pic = self.cleaned_data.get('profile_picture')
        if not pic or not hasattr(pic, 'content_type'):
            return pic
        if pic.content_type not in ALLOWED_IMAGE_TYPES:
            raise ValidationError('Please upload a JPG, PNG, or WebP image.')
        if pic.size > MAX_IMAGE_SIZE:
            raise ValidationError('Profile picture must be 2 MB or smaller.')
        return pic

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.cleaned_data.get('clear_licence'):
            profile.set_driving_licence('')
        elif self.cleaned_data.get('driving_licence_number'):
            profile.set_driving_licence(self.cleaned_data['driving_licence_number'])
        if commit:
            profile.save()
            if self.user and self.user.email != self.cleaned_data['email']:
                self.user.email = self.cleaned_data['email']
                self.user.save(update_fields=['email'])
        return profile


class SupportTicketForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ['category', 'booking_reference', 'subject', 'message']
        widgets = {
            'category': forms.Select(attrs={'class': 'form-control'}),
            'booking_reference': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'Optional (e.g., DRV-2026-A8F3K2)'}
            ),
            'subject': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'Brief summary of how we can help'}
            ),
            'message': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 4,
                    'placeholder': 'Share any details so our team can assist you quickly...',
                }
            ),
        }
