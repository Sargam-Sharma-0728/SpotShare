from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from .models import PaymentOrder
from .services import (PaymentConflict, booking_amount_paise, booking_for_renter,
                       confirm_booking, ensure_payable, razorpay_client, signature_is_valid)

class CreateOrder(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'sensitive'

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        booking = booking_for_renter(request.data.get('booking_id'), request.user)
        if booking is None:
            return Response({'detail': 'Booking not found.'}, status=404)
        try:
            ensure_payable(booking)
        except PaymentConflict as exc:
            return Response({'detail': str(exc)}, status=409)
        if not settings.RAZORPAY_ENABLED:
            return Response({'mode': 'demo'})
        amount = booking_amount_paise(booking)
        existing = PaymentOrder.objects.filter(booking=booking).first()
        if existing:
            return Response({'order_id': existing.razorpay_order_id, 'amount': existing.amount_paise,
                             'key_id': settings.RAZORPAY_KEY_ID})
        try:
            order = razorpay_client().order.create({
                'amount': amount, 'currency': 'INR', 'receipt': f'spotshare-booking-{booking.pk}',
                'notes': {'booking_id': str(booking.pk)},
            })
        except Exception:
            return Response({'detail': 'Payment provider could not create an order. Please retry.'}, status=502)
        try:
            saved = PaymentOrder.objects.create(booking=booking, razorpay_order_id=order['id'], amount_paise=amount)
        except IntegrityError:
            saved = PaymentOrder.objects.filter(booking=booking).first()
            if not saved:
                return Response({'detail': 'Payment order could not be saved. Please retry.'}, status=503)
        return Response({'order_id': saved.razorpay_order_id, 'amount': saved.amount_paise,
                         'key_id': settings.RAZORPAY_KEY_ID})

class VerifyPayment(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        if not settings.RAZORPAY_ENABLED:
            return Response({'detail': 'Razorpay is not configured.'}, status=404)
        booking = booking_for_renter(request.data.get('booking_id'), request.user)
        order_id = str(request.data.get('razorpay_order_id', ''))
        payment_id = str(request.data.get('razorpay_payment_id', ''))
        signature = str(request.data.get('razorpay_signature', ''))
        if booking is None or not order_id or not payment_id or not signature:
            return Response({'detail': 'Booking and payment verification fields are required.'}, status=400)
        try:
            ensure_payable(booking)
        except PaymentConflict:
            if not (booking.status == 'confirmed' and booking.payment_ref == payment_id):
                return Response({'detail': 'This booking is expired or no longer payable.'}, status=409)
        payment_order = PaymentOrder.objects.filter(booking=booking, razorpay_order_id=order_id).first()
        if payment_order is None:
            return Response({'detail': 'Payment order not found.'}, status=400)
        if not signature_is_valid(order_id, payment_id, signature):
            return Response({'detail': 'Payment signature is invalid.'}, status=400)
        if payment_order.paid_payment_id and payment_order.paid_payment_id != payment_id:
            return Response({'detail': 'This order was already paid with a different payment.'}, status=409)
        try:
            with transaction.atomic():
                payment_order.paid_payment_id = payment_id
                payment_order.save(update_fields=['paid_payment_id'])
                _, idempotent = confirm_booking(booking.pk, request.user, payment_id)
        except PaymentConflict:
            return Response({'detail': 'This booking is expired or no longer payable.'}, status=409)
        return Response({'status': 'confirmed', 'idempotent': idempotent})

class DemoConfirm(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        if settings.RAZORPAY_ENABLED:
            return Response({'detail': 'Demo payments are disabled while Razorpay is configured.'}, status=404)
        booking = booking_for_renter(request.data.get('booking_id'), request.user)
        if booking is None:
            return Response({'detail': 'Booking not found.'}, status=404)
        reference = f'demo_{booking.pk}'
        try:
            _, idempotent = confirm_booking(booking.pk, request.user, reference)
        except PaymentConflict as exc:
            return Response({'detail': str(exc)}, status=409)
        return Response({'status': 'confirmed', 'mode': 'demo', 'idempotent': idempotent})
