import hashlib
import hmac
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from bookings.models import Booking

class PaymentConflict(Exception):
    pass

def razorpay_client():
    import razorpay
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

def signature_is_valid(order_id, payment_id, signature, secret=None):
    secret = settings.RAZORPAY_KEY_SECRET if secret is None else secret
    expected = hmac.new(secret.encode('utf-8'), f'{order_id}|{payment_id}'.encode('utf-8'), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def booking_for_renter(booking_id, renter):
    try:
        return Booking.objects.get(pk=booking_id, renter=renter)
    except (Booking.DoesNotExist, ValueError, TypeError):
        return None

def ensure_payable(booking):
    if booking.status != Booking.Status.PENDING:
        raise PaymentConflict('This booking is no longer payable.')
    if booking.expires_at and booking.expires_at <= timezone.now():
        raise PaymentConflict('This booking has expired.')

@transaction.atomic
def confirm_booking(booking_id, renter, payment_reference):
    try:
        booking = Booking.objects.select_for_update().get(pk=booking_id, renter=renter)
    except Booking.DoesNotExist:
        raise PaymentConflict('Booking not found.')
    if booking.status == Booking.Status.CONFIRMED and booking.payment_ref == payment_reference:
        return booking, True
    ensure_payable(booking)
    booking.status = Booking.Status.CONFIRMED
    booking.payment_ref = payment_reference[:255]
    booking.save(update_fields=['status', 'payment_ref'])
    return booking, False

def booking_amount_paise(booking):
    return int((Decimal(booking.total_amount) * Decimal('100')).quantize(Decimal('1')))
