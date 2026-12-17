from django.db import models

class PaymentOrder(models.Model):
    booking = models.OneToOneField('bookings.Booking', on_delete=models.CASCADE, related_name='payment_order')
    razorpay_order_id = models.CharField(max_length=80, unique=True)
    amount_paise = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    paid_payment_id = models.CharField(max_length=100, blank=True, unique=True, null=True)

    def __str__(self):
        return f'{self.razorpay_order_id} ({self.booking_id})'
