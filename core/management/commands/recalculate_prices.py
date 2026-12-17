from django.core.management.base import BaseCommand
from listings.models import Listing
from pricing.engine import get_current_price

class Command(BaseCommand):
    help = 'Refresh dynamic prices for active listings.'
    def handle(self, *args, **options):
        for listing in Listing.objects.filter(is_active=True).iterator():
            get_current_price(listing)
        self.stdout.write(self.style.SUCCESS('Prices refreshed.'))
