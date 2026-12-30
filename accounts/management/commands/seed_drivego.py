from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.text import slugify

from accounts.models import Car


SAMPLE_CARS = [
    {
        'brand': 'Hyundai',
        'name': 'i20 Asta (O)',
        'category': 'Hatchback',
        'model_year': 2024,
        'fuel_type': 'Petrol',
        'transmission': 'Automatic',
        'seats': 5,
        'price_per_day': Decimal('1899.00'),
        'location': 'Bengaluru',
        'image_path': 'cars/hyundai-i20.jpg',
        'mileage': '19.6 km/l',
        'luggage_capacity': '311 L',
        'rating': Decimal('4.7'),
        'is_available': True,
        'is_recommended': False,
        'features': 'Electric Sunroof, Bose 7-Speaker Audio, Wireless Charging, 10.25" Touchscreen, Apple CarPlay & Android Auto, 6 Airbags, Rear Camera, Cruise Control',
        'description': (
            'The Hyundai i20 Asta (O) blends sharp European styling with effortless city drivability. '
            'Ideal for weekend getaways around Nandi Hills or daily commutes through Bengaluru traffic, '
            'it offers a plush cabin, Bose sound system, and top-tier safety features.'
        ),
    },
    {
        'brand': 'Maruti Suzuki',
        'name': 'Swift ZXi+',
        'category': 'Hatchback',
        'model_year': 2024,
        'fuel_type': 'Petrol',
        'transmission': 'Manual',
        'seats': 5,
        'price_per_day': Decimal('1599.00'),
        'location': 'Chennai',
        'image_path': 'cars/maruti-swift.jpg',
        'mileage': '24.8 km/l',
        'luggage_capacity': '265 L',
        'rating': Decimal('4.6'),
        'is_available': True,
        'is_recommended': False,
        'features': 'SmartPlay Pro+ Touchscreen, Wireless CarPlay, Auto Climate Control, Keyless Entry, Push Button Start, 6 Airbags, Rear AC Vents, LED Projector Headlamps',
        'description': (
            'India’s favourite agile hatchback delivers exceptional fuel economy and peppy city performance. '
            'Easy to park in tight urban lanes and light on the wallet, the Swift ZXi+ is perfect for solo '
            'business trips, couples, and short coastal drives along ECR.'
        ),
    },
    {
        'brand': 'Honda',
        'name': 'City ZX',
        'category': 'Sedan',
        'model_year': 2024,
        'fuel_type': 'Petrol',
        'transmission': 'CVT',
        'seats': 5,
        'price_per_day': Decimal('2799.00'),
        'location': 'Mumbai',
        'image_path': 'cars/honda-city.jpg',
        'mileage': '18.4 km/l',
        'luggage_capacity': '506 L',
        'rating': Decimal('4.8'),
        'is_available': True,
        'is_recommended': True,
        'features': 'Honda Sensing ADAS, Electric Sunroof, Leather Upholstery, LaneWatch Camera, Adaptive Cruise Control, 8" Display Audio, Rear Sunshade, 6 Airbags',
        'description': (
            'Executive comfort meets legendary reliability in the Honda City ZX CVT. '
            'With generous rear legroom, whisper-quiet cabin refinement, and a cavernous 506-litre boot, '
            'it is the benchmark sedan for corporate travel and Mumbai–Pune expressway journeys.'
        ),
    },
    {
        'brand': 'Hyundai',
        'name': 'Verna SX (O) Turbo',
        'category': 'Sedan',
        'model_year': 2024,
        'fuel_type': 'Petrol',
        'transmission': 'DCT',
        'seats': 5,
        'price_per_day': Decimal('3099.00'),
        'location': 'Hyderabad',
        'image_path': 'cars/hyundai-verna.jpg',
        'mileage': '20.6 km/l',
        'luggage_capacity': '528 L',
        'rating': Decimal('4.8'),
        'is_available': True,
        'is_recommended': False,
        'features': 'Ventilated & Heated Seats, Level 2 ADAS, Dual 10.25" Integrated Screens, Sunroof, Bose Premium Audio, Horizon LED DRL, Powered Driver Seat, Paddle Shifters',
        'description': (
            'Futuristic fastback design powered by a punchy turbo-petrol DCT drivetrain. '
            'The Verna SX (O) boasts a 5-star safety rating, ventilated front seats for warm Indian summers, '
            'and class-leading highway stability.'
        ),
    },
    {
        'brand': 'Hyundai',
        'name': 'Creta SX (O)',
        'category': 'SUV',
        'model_year': 2024,
        'fuel_type': 'Diesel',
        'transmission': 'Automatic',
        'seats': 5,
        'price_per_day': Decimal('3699.00'),
        'location': 'Bengaluru',
        'image_path': 'cars/hyundai-creta.jpg',
        'mileage': '19.1 km/l',
        'luggage_capacity': '433 L',
        'rating': Decimal('4.9'),
        'is_available': True,
        'is_recommended': True,
        'features': 'Panoramic Sunroof, 360° Surround Camera, Level 2 ADAS, Ventilated Front Seats, Dual-Zone Climate Control, Bose Audio, Wireless Charger, Voice Commands',
        'description': (
            'India’s bestselling mid-size SUV combines commanding road presence with effortless highway cruising. '
            'Equipped with a panoramic sunroof, dual-zone climate control, and advanced driver assistance, '
            'the Creta SX (O) is ideal for family road trips to Coorg, Ooty, or Goa.'
        ),
    },
    {
        'brand': 'Kia',
        'name': 'Seltos GTX+ Tech',
        'category': 'SUV',
        'model_year': 2024,
        'fuel_type': 'Petrol',
        'transmission': 'DCT',
        'seats': 5,
        'price_per_day': Decimal('3799.00'),
        'location': 'Delhi NCR',
        'image_path': 'cars/kia-seltos.jpg',
        'mileage': '17.9 km/l',
        'luggage_capacity': '433 L',
        'rating': Decimal('4.8'),
        'is_available': True,
        'is_recommended': False,
        'features': 'Dual-Pane Panoramic Sunroof, Head-Up Display, 360° Camera, Blind Spot Monitor, Air Purifier, Ventilated Seats, Bose 8-Speaker System, Ambient Lighting',
        'description': (
            'Crisp styling, responsive turbo acceleration, and a tech-loaded cockpit define the Kia Seltos GTX+. '
            'Its built-in smart air purifier and plush highway damping make it a top choice for Delhi NCR '
            'business trips and Agra–Jaipur Golden Triangle tours.'
        ),
    },
    {
        'brand': 'Toyota',
        'name': 'Innova Crysta 2.4 ZX',
        'category': 'MPV',
        'model_year': 2023,
        'fuel_type': 'Diesel',
        'transmission': 'Manual',
        'seats': 7,
        'price_per_day': Decimal('4499.00'),
        'location': 'Kochi',
        'image_path': 'cars/toyota-innova-crysta.jpg',
        'mileage': '15.6 km/l',
        'luggage_capacity': '300 L',
        'rating': Decimal('4.9'),
        'is_available': True,
        'is_recommended': True,
        'features': 'Captain Second-Row Seats, Rear AC Vents on All Rows, Leather Interior, Touchscreen Infotainment, 7 Airbags, Cruise Control, Eco & Power Modes, Hill Start Assist',
        'description': (
            'The undisputed champion of long-distance Indian family travel. '
            'With spacious captain seats, rock-solid Toyota dependability, and supreme ride comfort over '
            'ghat roads, the Innova Crysta turns Munnar, Wayanad, and group trips into pure relaxation.'
        ),
    },
    {
        'brand': 'Mahindra',
        'name': 'XUV700 AX7L',
        'category': 'SUV',
        'model_year': 2024,
        'fuel_type': 'Diesel',
        'transmission': 'Automatic',
        'seats': 7,
        'price_per_day': Decimal('4799.00'),
        'location': 'Pune',
        'image_path': 'cars/mahindra-xuv700.jpg',
        'mileage': '16.5 km/l',
        'luggage_capacity': '240 L',
        'rating': Decimal('4.9'),
        'is_available': True,
        'is_recommended': True,
        'features': 'Skyroof Panoramic Sunroof, AdrenoX Dual 10.25" Screens, Sony 12-Speaker 3D Audio, Level 2 ADAS, Flush Smart Door Handles, 360° Camera, 7 Airbags, Electronic Parking Brake',
        'description': (
            'India’s flagship 7-seater SUV pairs muscular performance with near-luxury technology. '
            'With Sony 3D surround sound, a giant Skyroof, and effortless torque, the XUV700 AX7L makes '
            'every expressway drive unforgettable.'
        ),
    },
    {
        'brand': 'Tata',
        'name': 'Nexon EV Empowered+',
        'category': 'Electric',
        'model_year': 2024,
        'fuel_type': 'Electric',
        'transmission': 'Automatic',
        'seats': 5,
        'price_per_day': Decimal('2999.00'),
        'location': 'Bengaluru',
        'image_path': 'cars/tata-nexon-ev.jpg',
        'mileage': '465 km range',
        'luggage_capacity': '350 L',
        'rating': Decimal('4.8'),
        'is_available': True,
        'is_recommended': False,
        'features': '40.5 kWh Fast-Charge Battery, 12.3" Cinematic Touchscreen, Ventilated Seats, Electric Sunroof, 360° Camera, V2L & V2V Charging, JBL Premium Audio, 6 Airbags',
        'description': (
            'Drive silently with zero tailpipe emissions and dramatically lower running costs. '
            'The Tata Nexon EV Empowered+ Long Range offers a real-world range ideal for both city errands '
            'and intercity trips, backed by DC fast charging and a 5-star Global NCAP rating.'
        ),
    },
    {
        'brand': 'Toyota',
        'name': 'Fortuner 4x4 Legender',
        'category': 'Luxury SUV',
        'model_year': 2024,
        'fuel_type': 'Diesel',
        'transmission': 'Automatic',
        'seats': 7,
        'price_per_day': Decimal('6499.00'),
        'location': 'Jaipur',
        'image_path': 'cars/toyota-fortuner.jpg',
        'mileage': '14.2 km/l',
        'luggage_capacity': '296 L',
        'rating': Decimal('4.9'),
        'is_available': True,
        'is_recommended': False,
        'features': '4x4 Terrain Management, Powered Tailgate, Ventilated Leather Seats, Dual-Zone Auto AC, JBL 11-Speaker Audio, Wireless Charging, 7 Airbags, Cruise Control, Bi-Beam LED Lamps',
        'description': (
            'Unmatched authority, off-road capability, and luxury presence rolled into one iconic SUV. '
            'Whether arriving at a destination wedding in Jaipur or heading out on a desert expedition, '
            'the Toyota Fortuner delivers effortless command over every terrain.'
        ),
    },
]


class Command(BaseCommand):
    help = 'Seed DriveGo with 10 Indian-market vehicles stored in MySQL.'

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0

        for data in SAMPLE_CARS:
            image_rel = data['image_path']
            full_img_path = Path(settings.MEDIA_ROOT) / image_rel
            slug = slugify(f"{data['brand']}-{data['name']}-{data['model_year']}")

            defaults = {k: v for k, v in data.items() if k != 'image_path'}
            defaults['slug'] = slug
            if full_img_path.exists():
                defaults['image'] = image_rel

            car, created = Car.objects.update_or_create(
                brand=data['brand'],
                name=data['name'],
                model_year=data['model_year'],
                defaults=defaults,
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'  + Added {car.full_name} (₹{car.price_per_day:,.0f}/day)'))
            else:
                updated_count += 1
                self.stdout.write(f'  ~ Updated {car.full_name}')

        self.stdout.write(
            self.style.SUCCESS(
                f'DriveGo seed complete: {created_count} created, {updated_count} updated (total cars: {Car.objects.count()}).'
            )
        )
