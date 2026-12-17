import hashlib, hmac, math, secrets
from datetime import timedelta
from decimal import Decimal
from django.db import transaction, IntegrityError
from django.db.models import Sum, Count
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from listings.models import Listing, SearchLog
from pricing.models import PriceHistory
from pricing.engine import get_current_price, quote
from bookings.models import Booking
from apikeys.models import APIKey, APIUsage
from .serializers import (ListingSerializer, BookingSerializer, PriceHistorySerializer, APIKeySerializer,
                          CreatedAPIKeySerializer, DashboardSerializer)
from .permissions import IsOwnerOrReadOnly

class ListingViewSet(viewsets.ModelViewSet):
    serializer_class = ListingSerializer
    permission_classes = [IsOwnerOrReadOnly]
    def get_queryset(self):
        qs = Listing.objects.filter(is_active=True).select_related('owner')
        p = self.request.query_params
        city, category = p.get('city'), p.get('category')
        if city: qs = qs.filter(city__icontains=city)
        if category: qs = qs.filter(category=category)
        if category == 'rooms':
            if p.get('property_type'): qs = qs.filter(property_type=p['property_type'])
            if p.get('bedrooms'): qs = qs.filter(bedrooms__gte=p['bedrooms'])
        if p.get('min_price'): qs = qs.filter(current_price__gte=p['min_price'])
        if p.get('max_price'): qs = qs.filter(current_price__lte=p['max_price'])
        if p.get('q'): qs = qs.filter(title__icontains=p['q']) | qs.filter(description__icontains=p['q'])
        if p.get('lat') and p.get('lng') and p.get('radius_km'):
            try:
                lat, lng, radius = float(p['lat']), float(p['lng']), float(p['radius_km'])
                ids = []
                for item in qs.exclude(latitude__isnull=True).exclude(longitude__isnull=True).only('id','latitude','longitude').iterator():
                    a,b = math.radians(float(item.latitude)), math.radians(float(item.longitude))
                    dlat,dlng = a-math.radians(lat), b-math.radians(lng)
                    h = math.sin(dlat/2)**2 + math.cos(a)*math.cos(math.radians(lat))*math.sin(dlng/2)**2
                    if 6371*2*math.asin(math.sqrt(h)) <= radius: ids.append(item.id)
                qs = qs.filter(pk__in=ids)
            except ValueError: pass
        ordering = p.get('ordering','-created_at')
        if ordering.lstrip('-') in {'created_at','current_price','title'}: qs = qs.order_by(ordering)
        return qs
    def list(self, request, *args, **kwargs):
        city, category = request.query_params.get('city',''), request.query_params.get('category','')
        if city or category: SearchLog.objects.create(city=city, category=category)
        return super().list(request,*args,**kwargs)
    def perform_create(self, serializer):
        owner = self.request.user
        if not owner.is_authenticated: raise PermissionError('Authentication required.')
        if hasattr(owner, 'profile') and owner.profile.role != 'owner':
            owner.profile.role = 'owner'; owner.profile.save(update_fields=['role'])
        serializer.save(owner=owner, current_price=serializer.validated_data.get('base_price'))
    def destroy(self, request, *args, **kwargs):
        listing = self.get_object(); self.check_object_permissions(request, listing)
        listing.is_active = False; listing.save(update_fields=['is_active','updated_at'])
        return Response(status=status.HTTP_204_NO_CONTENT)
    @action(detail=False, methods=['get'], permission_classes=[IsAuthenticated])
    def mine(self, request):
        page = self.paginate_queryset(Listing.objects.filter(owner=request.user).order_by('-created_at'))
        return self.get_paginated_response(self.get_serializer(page, many=True).data)
    @action(detail=False, methods=['get'], permission_classes=[AllowAny], url_path='suggest-price')
    def suggest_price(self, request):
        from pricing.suggest import suggest_base_price
        p=request.query_params
        try:
            amenities=p.getlist('amenities') or [x.strip() for x in p.get('amenities','').split(',') if x.strip()]
            price, lines=suggest_base_price(p.get('city',''),p.get('property_type',''),p.get('bedrooms',0),p.get('bathrooms',0),p.get('area_sqft',0),p.get('furnishing','unfurnished'),amenities)
        except (TypeError, ValueError):
            return Response({'detail':'bedrooms, bathrooms, and area_sqft must be numbers.'},status=400)
        return Response({'base_price':str(price),'min_price':str((price*Decimal('.85')).quantize(Decimal('1'))),'max_price':str((price*Decimal('1.30')).quantize(Decimal('1'))),'explanations':lines})
    @action(detail=True, methods=['get'])
    def price_history(self, request, pk=None):
        listing=self.get_object()
        rows=PriceHistory.objects.filter(listing=listing)
        return Response(PriceHistorySerializer(rows,many=True).data)
    @action(detail=True, methods=['get'])
    def quote(self, request, pk=None):
        listing=self.get_object()
        from django.utils.dateparse import parse_datetime
        start,end=parse_datetime(request.query_params.get('start','')),parse_datetime(request.query_params.get('end',''))
        if not start or not end: return Response({'detail':'Provide ISO-8601 start and end datetimes.'},status=400)
        if timezone.is_naive(start): start=timezone.make_aware(start)
        if timezone.is_naive(end): end=timezone.make_aware(end)
        try: q=quote(listing,start,end)
        except ValueError as exc: return Response({'detail':str(exc)},status=400)
        return Response({k:(str(v) if isinstance(v,Decimal) else v) for k,v in q.items()})
    @action(detail=True, methods=['get'])
    def availability(self, request, pk=None):
        listing=self.get_object()
        now=timezone.now()
        Booking.objects.filter(listing=listing,status='pending',expires_at__lte=now).update(status='cancelled')
        rows=Booking.objects.filter(listing=listing,status__in=['pending','confirmed'],end_at__gt=now).order_by('start_at')
        return Response([{'start_at':b.start_at,'end_at':b.end_at} for b in rows])

class BookingListCreate(APIView):
    permission_classes=[IsAuthenticated]
    throttle_scope='sensitive'
    @extend_schema(responses=BookingSerializer(many=True))
    def get(self, request): return Response(BookingSerializer(Booking.objects.filter(renter=request.user),many=True).data)
    @extend_schema(request=BookingSerializer, responses={201: BookingSerializer})
    def post(self, request):
        data=request.data.copy()
        if data.get('months') is not None:
            from datetime import date, datetime, time
            from calendar import monthrange
            from django.utils.dateparse import parse_date
            try:
                months=int(data.get('months'))
                move=parse_date(str(data.get('move_in_date','')))
                if not move or not 1 <= months <= 12: raise ValueError
                month_index=move.month-1+months
                year=move.year+month_index//12
                month=month_index%12+1
                end_date=date(year,month,min(move.day,monthrange(year,month)[1]))
                start_dt=timezone.make_aware(datetime.combine(move,time.min))
                end_dt=timezone.make_aware(datetime.combine(end_date,time.min))
                data['start_at']=start_dt.isoformat(); data['end_at']=end_dt.isoformat()
            except (TypeError,ValueError):
                return Response({'detail':'Provide a valid move_in_date and months from 1 to 12.'},status=400)
        ser=BookingSerializer(data=data)
        if not ser.is_valid(): return Response(ser.errors,status=400)
        listing=ser.validated_data['listing']; start=ser.validated_data['start_at']; end=ser.validated_data['end_at']
        now=timezone.now()
        if listing.owner_id == request.user.id: return Response({'detail':'Owners cannot book their own listing.'},status=400)
        same_day_day_booking = listing.price_unit == 'day' and timezone.localtime(start).date() == timezone.localdate(now)
        if start <= now and not same_day_day_booking: return Response({'detail':'Start time must be in the future.'},status=400)
        if same_day_day_booking and end <= now: return Response({'detail':'End time must be in the future.'},status=400)
        if end <= start: return Response({'detail':'End time must be after start time.'},status=400)
        if listing.category == 'rooms' and (end.year-start.year)*12 + end.month-start.month > 12:
            return Response({'detail':'Room bookings cannot exceed 12 months.'},status=400)
        if listing.category != 'rooms' and end-start > timedelta(days=90): return Response({'detail':'Bookings cannot exceed 90 days.'},status=400)
        try:
            with transaction.atomic():
                listing=Listing.objects.select_for_update().get(pk=listing.pk,is_active=True)
                Booking.objects.filter(listing=listing,status='pending',expires_at__lte=now).update(status='cancelled')
                overlap=Booking.objects.filter(listing=listing,status__in=['pending','confirmed'],start_at__lt=end,end_at__gt=start).exists()
                if overlap: return Response({'detail':'This listing is already booked for that time.'},status=409)
                q=quote(listing,start,end)
                b=Booking.objects.create(listing=listing,renter=request.user,start_at=start,end_at=end,price_at_booking=q['unit_price'],total_amount=q['total'],status='pending',expires_at=now+timedelta(minutes=15))
            return Response(BookingSerializer(b).data,status=201)
        except IntegrityError:
            return Response({'detail':'This listing is already booked for that time.'},status=409)

class BookingCancel(APIView):
    permission_classes=[IsAuthenticated]
    @extend_schema(request=OpenApiTypes.OBJECT, responses=BookingSerializer)
    def post(self,request,pk):
        b=get_object_or_404(Booking,pk=pk,renter=request.user)
        if b.status not in ('pending','confirmed'): return Response({'detail':'Booking cannot be cancelled.'},status=400)
        b.status='cancelled'; b.save(update_fields=['status'])
        return Response(BookingSerializer(b).data)

class Dashboard(APIView):
    permission_classes=[IsAuthenticated]
    @extend_schema(responses=DashboardSerializer)
    def get(self,request):
        if not hasattr(request.user,'profile') or request.user.profile.role != 'owner':
            return Response({'detail':'Owner account required.'},status=403)
        owned=Listing.objects.filter(owner=request.user)
        bookings=Booking.objects.filter(listing__owner=request.user,status__in=['confirmed','completed'])
        revenue=bookings.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        now=timezone.now(); window_start=now-timedelta(days=30)
        per_listing=[]; occupancy_values=[]
        for listing in owned:
            reserved=0
            for booking in listing.bookings.filter(status__in=['confirmed','completed'],start_at__lt=now,end_at__gt=window_start):
                reserved += max(0,(min(booking.end_at,now)-max(booking.start_at,window_start)).total_seconds())
            pct=round(min(100,reserved/(30*86400)*100),2)
            occupancy_values.append(pct)
            per_listing.append({'id':listing.id,'title':listing.title,'bookings':listing.bookings.count(),'occupancy_pct':pct})
        occupancy=round(sum(occupancy_values)/len(occupancy_values),2) if occupancy_values else 0
        return Response({'revenue':str(revenue),'bookings_count':bookings.count(),'occupancy_pct':occupancy,'listings':per_listing})

class Keys(APIView):
    permission_classes=[IsAuthenticated]
    throttle_scope='sensitive'
    @extend_schema(responses=APIKeySerializer(many=True))
    def get(self,request): return Response(APIKeySerializer(APIKey.objects.filter(owner=request.user),many=True).data)
    @extend_schema(request=OpenApiTypes.OBJECT, responses=CreatedAPIKeySerializer)
    def post(self,request):
        label=str(request.data.get('label','API key')).strip()
        try: limit=int(request.data.get('rate_limit_per_min',60))
        except (TypeError,ValueError): return Response({'detail':'rate_limit_per_min must be an integer from 1 to 1000.'},status=400)
        if not label or len(label)>120 or not 1<=limit<=1000: return Response({'detail':'Provide a label up to 120 characters and rate limit from 1 to 1000.'},status=400)
        raw='ss_'+secrets.token_urlsafe(32)
        obj=APIKey.objects.create(owner=request.user,label=label,key_prefix=raw[:10],key_hash=hashlib.sha256(raw.encode()).hexdigest(),rate_limit_per_min=limit)
        return Response({**APIKeySerializer(obj).data,'key':raw},status=201)
    @extend_schema(request=OpenApiTypes.OBJECT, responses={204: None})
    def delete(self,request):
        key=get_object_or_404(APIKey,pk=request.data.get('id'),owner=request.user)
        key.revoked=True; key.save(update_fields=['revoked']); return Response(status=204)

class PublicListings(APIView):
    permission_classes=[AllowAny]
    authentication_classes=[]
    @extend_schema(responses=ListingSerializer(many=True))
    def get(self,request):
        raw=request.headers.get('X-API-Key','')
        if not raw: return Response({'detail':'API key required.'},status=401)
        digest=hashlib.sha256(raw.encode()).hexdigest()
        key=APIKey.objects.filter(key_prefix=raw[:10], revoked=False).first()
        if not key or not hmac.compare_digest(key.key_hash, digest): return Response({'detail':'Invalid or revoked API key.'},status=401)
        now=timezone.now()
        with transaction.atomic():
            count=APIUsage.objects.filter(api_key=key,occurred_at__gte=now-timedelta(minutes=1)).count()
            if count >= key.rate_limit_per_min: return Response({'detail':'Rate limit exceeded.'},status=429,headers={'Retry-After':'60'})
            APIUsage.objects.create(api_key=key)
            key.last_used_at=now; key.save(update_fields=['last_used_at'])
        qs=Listing.objects.filter(is_active=True)
        if request.query_params.get('city'): qs=qs.filter(city__icontains=request.query_params['city'])
        return Response(ListingSerializer(qs[:100],many=True).data)

@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(['GET'])
@permission_classes([AllowAny])
def home(request):
    return Response({'name':'SpotShare','status':'ready','api':'/api/listings/','docs':'/api/docs/'})
