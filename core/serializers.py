from rest_framework import serializers
from listings.models import Listing
from bookings.models import Booking
from pricing.models import PriceHistory
from apikeys.models import APIKey
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

class ListingSerializer(serializers.ModelSerializer):
    owner_username = serializers.CharField(source='owner.username', read_only=True)
    current_price = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    class Meta:
        model = Listing
        fields = '__all__'
        read_only_fields = ('owner','created_at','updated_at','price_updated_at')
    @extend_schema_field(OpenApiTypes.DECIMAL)
    def get_current_price(self, obj):
        from pricing.engine import get_current_price
        return get_current_price(obj)
    def get_address(self, obj) -> str:
        address, city = obj.address.strip().rstrip(',').strip(), obj.city.strip()
        if city and address.casefold().endswith(city.casefold()):
            address = address[:-len(city)].rstrip(',').strip()
        return address
    def validate(self, attrs):
        obj = self.instance
        category = attrs.get('category', getattr(obj, 'category', None))
        property_type = attrs.get('property_type', getattr(obj, 'property_type', ''))
        if category == Listing.Category.ROOMS and not property_type:
            raise serializers.ValidationError({'property_type': 'Choose pg, room, or flat for Rooms & Flats.'})
        if category == Listing.Category.ROOMS:
            attrs.setdefault('price_unit', Listing.PriceUnit.MONTH)
        description = attrs.get('description', getattr(obj, 'description', ''))
        if len(description or '') > 4000:
            raise serializers.ValidationError({'description': 'Use at most 4,000 characters.'})
        image_url = attrs.get('image_url', getattr(obj, 'image_url', ''))
        if image_url:
            from urllib.parse import urlsplit
            if urlsplit(image_url).scheme not in ('http', 'https'):
                raise serializers.ValidationError({'image_url': 'Image URL must use HTTP or HTTPS.'})
        latitude = attrs.get('latitude', getattr(obj, 'latitude', None))
        longitude = attrs.get('longitude', getattr(obj, 'longitude', None))
        if latitude is not None and not -90 <= latitude <= 90:
            raise serializers.ValidationError({'latitude': 'Latitude must be between -90 and 90.'})
        if longitude is not None and not -180 <= longitude <= 180:
            raise serializers.ValidationError({'longitude': 'Longitude must be between -180 and 180.'})
        capacity = attrs.get('capacity', getattr(obj, 'capacity', 1))
        if capacity < 1 or capacity > 500:
            raise serializers.ValidationError({'capacity': 'Capacity must be between 1 and 500.'})
        values = {k: attrs.get(k, getattr(obj,k,None) if obj else None) for k in ('min_price','base_price','max_price','current_price')}
        if all(v is not None for v in values.values()):
            if not (0 < values['min_price'] <= values['base_price'] <= values['max_price']):
                raise serializers.ValidationError('Prices must satisfy 0 < min_price <= base_price <= max_price.')
            if not values['min_price'] <= values['current_price'] <= values['max_price']:
                raise serializers.ValidationError('current_price must be within the price band.')
        return attrs

class BookingSerializer(serializers.ModelSerializer):
    listing_title = serializers.CharField(source='listing.title', read_only=True)
    class Meta:
        model = Booking
        fields = '__all__'
        read_only_fields = ('renter','price_at_booking','total_amount','status','expires_at','created_at')

class PriceHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceHistory
        fields = ('old_price','new_price','multipliers','reason','created_at')

class APIKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ('id','label','key_prefix','rate_limit_per_min','revoked','created_at','last_used_at')
        read_only_fields = ('id','key_prefix','revoked','created_at','last_used_at')

class OwnerListingMetricSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    bookings = serializers.IntegerField()
    occupancy_pct = serializers.FloatField()

class DashboardSerializer(serializers.Serializer):
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    bookings_count = serializers.IntegerField()
    occupancy_pct = serializers.FloatField()
    listings = OwnerListingMetricSerializer(many=True)

class CreatedAPIKeySerializer(APIKeySerializer):
    key = serializers.CharField()
    class Meta(APIKeySerializer.Meta):
        fields = (*APIKeySerializer.Meta.fields, 'key')
