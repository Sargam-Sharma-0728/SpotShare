from django.db import models

# Create your models here.
from django.db import models

class PricingRule(models.Model):
    class Factor(models.TextChoices):
        TIME = 'time', 'Time'
        DEMAND = 'demand', 'Demand'
        UTILIZATION = 'utilization', 'Utilization'
        URGENCY = 'urgency', 'Urgency'
    category = models.CharField(max_length=20, null=True, blank=True)
    factor = models.CharField(max_length=20, choices=Factor.choices)
    name = models.CharField(max_length=100, unique=True)
    condition = models.JSONField(default=dict, blank=True)
    multiplier = models.DecimalField(max_digits=4, decimal_places=2)
    active = models.BooleanField(default=True)
    def __str__(self): return self.name

class PriceHistory(models.Model):
    listing = models.ForeignKey('listings.Listing', on_delete=models.CASCADE, related_name='price_history')
    old_price = models.DecimalField(max_digits=10, decimal_places=2)
    new_price = models.DecimalField(max_digits=10, decimal_places=2)
    multipliers = models.JSONField(default=dict)
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ['-created_at']

class EventFlag(models.Model):
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=100, db_index=True)
    start_date = models.DateField()
    end_date = models.DateField()
    multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=1)
    def __str__(self): return f'{self.name} — {self.city}'
