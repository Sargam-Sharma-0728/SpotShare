from django.db import models

# Create your models here.
from django.conf import settings
from django.db import models

class UserProfile(models.Model):
    class Role(models.TextChoices):
        RENTER = 'renter', 'Renter'
        OWNER = 'owner', 'Owner'
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.RENTER)
    phone = models.CharField(max_length=40, blank=True)
    def __str__(self): return f'{self.user.username} ({self.role})'
