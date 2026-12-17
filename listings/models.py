from django.db import models

# Create your models here.
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

class Listing(models.Model):
    class Category(models.TextChoices):
        PARKING = 'parking', 'Parking'
        STORAGE = 'storage', 'Storage'
        EQUIPMENT = 'equipment', 'Equipment'
        ROOMS = 'rooms', 'Rooms & Flats'
    class PropertyType(models.TextChoices):
        PG = 'pg', 'PG bed'
        ROOM = 'room', 'Room'
        FLAT = 'flat', 'Flat'
    class Furnishing(models.TextChoices):
        UNFURNISHED = 'unfurnished', 'Unfurnished'
        SEMI = 'semi', 'Semi furnished'
        FURNISHED = 'furnished', 'Furnished'
    class PriceUnit(models.TextChoices):
        HOUR = 'hour', 'Hour'
        DAY = 'day', 'Day'
        MONTH = 'month', 'Month'
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings')
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=20, choices=Category.choices)
    property_type = models.CharField(max_length=12, choices=PropertyType.choices, blank=True)
    bedrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    bathrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    area_sqft = models.PositiveIntegerField(null=True, blank=True)
    furnishing = models.CharField(max_length=16, choices=Furnishing.choices, blank=True)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    capacity = models.PositiveIntegerField(default=1)
    amenities = models.JSONField(default=list, blank=True)
    image_url = models.URLField(blank=True)
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    min_price = models.DecimalField(max_digits=10, decimal_places=2)
    max_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2)
    price_unit = models.CharField(max_length=10, choices=PriceUnit.choices, default=PriceUnit.DAY)
    price_locked = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    price_updated_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['city','category','is_active'])]
    def clean(self):
        if self.category == self.Category.ROOMS and not self.property_type:
            raise ValidationError({'property_type': 'Choose a property type for Rooms & Flats.'})
        if self.category == self.Category.ROOMS and not self.price_unit:
            self.price_unit = self.PriceUnit.MONTH
        if self.min_price is not None and self.base_price is not None and self.max_price is not None:
            if not (Decimal('0') < self.min_price <= self.base_price <= self.max_price):
                raise ValidationError('Prices must satisfy 0 < min_price <= base_price <= max_price.')
            if self.current_price is not None and not self.min_price <= self.current_price <= self.max_price:
                raise ValidationError('current_price must be within the minimum and maximum price.')
    def save(self, *args, **kwargs):
        if self.category == self.Category.ROOMS and self.price_unit == self.PriceUnit.DAY:
            self.price_unit = self.PriceUnit.MONTH
        return super().save(*args, **kwargs)
    def __str__(self): return self.title

class SearchLog(models.Model):
    city = models.CharField(max_length=100, blank=True)
    category = models.CharField(max_length=20, blank=True)
    searched_at = models.DateTimeField(auto_now_add=True, db_index=True)
