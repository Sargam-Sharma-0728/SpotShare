from django.db import models

# Create your models here.
from django.conf import settings
from django.db import models

class APIKey(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='api_keys')
    label = models.CharField(max_length=120)
    key_prefix = models.CharField(max_length=12, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True)
    rate_limit_per_min = models.PositiveIntegerField(default=60)
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    def __str__(self): return f'{self.label} ({self.key_prefix})'

class APIUsage(models.Model):
    api_key = models.ForeignKey(APIKey, on_delete=models.CASCADE, related_name='usage')
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
