from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db.models import F
from accounts.models import UserProfile
from listings.models import Listing, SearchLog
from pricing.suggest import suggest_base_price
from pricing.models import PricingRule, PriceHistory, EventFlag
from bookings.models import Booking

class Command(BaseCommand):
    help = 'Create repeatable SpotShare demo data.'
    def handle(self, *args, **options):
        User=get_user_model()
        owner,_=User.objects.get_or_create(username='owner_demo',defaults={'email':'owner@example.test'})
        owner.set_password('Demo@12345'); owner.save()
        renter,_=User.objects.get_or_create(username='renter_demo',defaults={'email':'renter@example.test'})
        renter.set_password('Demo@12345'); renter.save()
        UserProfile.objects.update_or_create(user=owner,defaults={'role':'owner'})
        UserProfile.objects.update_or_create(user=renter,defaults={'role':'renter'})
        rules=[
          ('Parking office-hours peak','parking','time',{'days':[1,2,3,4,5],'hours':[9,17]},'1.20'),
          ('Weekend premium','parking','time',{'days':[0,6]},'1.10'),
          ('Late-night discount','parking','time',{'hours':[0,6]},'0.90'),
          ('Low demand','', 'demand',{'max':0.5},'0.90'),
          ('High demand','', 'demand',{'min':2.0},'1.25'),
          ('Low utilization','', 'utilization',{'max_pct':20},'0.90'),
          ('High utilization','', 'utilization',{'min_pct':70},'1.15'),
          ('Last-minute booking','', 'urgency',{'hours_before_max':6},'1.15'),
          ('Advance booking','', 'urgency',{'days_before_min':14},'0.90'),
          ('Student admission season','rooms','time',{'months':[6,7,8]},'1.15'),
          ('Room off-season','rooms','time',{'months':[12,1]},'0.92'),
          ('Rooms high demand','rooms','demand',{'min':2.0},'1.20'),
          ('Rooms low utilization','rooms','utilization',{'max_pct':20},'0.92'),
          ('Rooms high utilization','rooms','utilization',{'min_pct':70},'1.10'),
          ('Rooms move-in within 7 days','rooms','urgency',{'hours_before_max':168},'1.08'),
          ('Rooms advance booking','rooms','urgency',{'days_before_min':30},'0.95'),
        ]
        for name,category,factor,condition,mult in rules:
            PricingRule.objects.update_or_create(name=name,defaults={'category':category or None,'factor':factor,'condition':condition,'multiplier':Decimal(mult),'active':True})
        examples=[
          ('Covered car park near Rajwada','parking','Indore','Rajwada, Indore','Secure covered parking a short walk from the market.',550),
          ('EV-ready office parking','parking','Indore','Vijay Nagar, Indore','Reserved covered bay with EV charging access.',700),
          ('Gated overnight parking','parking','Bhopal','MP Nagar, Bhopal','24-hour gated parking close to offices.',400),
          ('Weekend visitor parking','parking','Bhopal','Arera Colony, Bhopal','Easy-access parking for shopping and visits.',350),
          ('Dry household storage room','storage','Indore','Palasia, Indore','Clean, ventilated storage with monitored entry.',900),
          ('Small business stock room','storage','Indore','Scheme 54, Indore','Ground-floor stock room with flexible access.',1200),
          ('Document storage locker','storage','Bhopal','Shahpura, Bhopal','Secure lockable storage for boxes and records.',500),
          ('Furniture storage unit','storage','Bhopal','Kolar Road, Bhopal','Ground-level unit suitable for furniture.',1000),
          ('Portable projector kit','equipment','Indore','New Palasia, Indore','Projector and screen for a small event.',800),
          ('Professional camera kit','equipment','Indore','AB Road, Indore','Mirrorless camera kit with two lenses.',1500),
          ('PA speaker set','equipment','Bhopal','TT Nagar, Bhopal','Two powered speakers and a compact mixer.',1100),
          ('Power tool bundle','equipment','Bhopal','Hoshangabad Road, Bhopal','Drill, driver and basic workshop tools.',650),
          ('Secure market parking bay','parking','Indore','MG Road, Indore','A secure parking bay beside the central market.',450),
        ]
        listings=[]
        for i,(title,category,city,address,description,base) in enumerate(examples):
            obj,_=Listing.objects.update_or_create(owner=owner,title=title,defaults={
              'category':category,'city':city,'address':address,'description':description,
              'latitude':Decimal('22.7196') if city=='Indore' else Decimal('23.2599'),
              'longitude':Decimal('75.8577') if city=='Indore' else Decimal('77.4126'),
              'capacity':1 if category!='storage' else 20,'amenities':['secure access','flexible booking'],
              'image_url': '',
              'base_price':Decimal(base),'min_price':Decimal(base)*Decimal('.65'),
              'max_price':Decimal(base)*Decimal('1.8'),'current_price':Decimal(base),
              'price_unit':'hour' if category=='equipment' else ('month' if category=='storage' else 'day'),
              'price_locked':False,'is_active':True})
            listings.append(obj)
        rooms=[
          ('PG bed near Super Corridor','pg',0,1,180,'semi','Indore','Super Corridor','PG bed close to the IT parks and campus shuttle.', ['wifi','ac','security'], 'photo-1555854877-bab0e564b8d5'),
          ('Shared room in MP Nagar','room',1,1,260,'semi','Bhopal','MP Nagar','Bright shared room near offices and bus routes.', ['wifi','lift','parking'], 'photo-1522708323590-d24dbb6b0267'),
          ('Private room in Palasia','room',1,1,350,'furnished','Indore','Palasia','Private furnished room with secure building access.', ['wifi','ac','security'], 'photo-1505693416388-ac5ce068fe85'),
          ('Compact 1BHK in Kolar','flat',1,1,620,'unfurnished','Bhopal','Kolar Road','Sunny one-bedroom flat with a practical layout.', ['parking','lift'], 'photo-1600210492486-724fe5c67fb0'),
          ('Family 2BHK in Vijay Nagar','flat',2,2,940,'semi','Indore','Vijay Nagar','Two-bedroom home near shops and the business district.', ['lift','parking','security'], 'photo-1600607687939-ce8a6c25118c'),
          ('Premium 3BHK with pool and gym','flat',3,3,1500,'furnished','Bhopal','Arera Colony','Spacious furnished home with resident pool and gym.', ['pool','gym','lift','ac','security'], 'photo-1600585154340-be6161a56a0c'),
          ('Studio flat in New Palasia','flat',1,1,420,'furnished','Indore','New Palasia','Efficient studio flat with furnished kitchenette.', ['wifi','ac','power backup'], 'photo-1600607687920-4e2a09cf159d'),
        ]
        for i,(title,ptype,beds,baths,area,furn,city,locality,description,amenities,photo) in enumerate(rooms):
            base,_lines=suggest_base_price(city,ptype,beds,baths,area,furn,amenities)
            obj,_=Listing.objects.update_or_create(owner=owner,title=title,defaults={
              'category':'rooms','property_type':ptype,'bedrooms':beds or None,'bathrooms':baths,'area_sqft':area,'furnishing':furn,
              'city':city,'address':f'{locality}, {city}','description':description,
              'latitude':Decimal('22.7196') if city=='Indore' else Decimal('23.2599'),
              'longitude':Decimal('75.8577') if city=='Indore' else Decimal('77.4126'),
              'capacity':1 if ptype!='pg' else 1,'amenities':amenities,
              'image_url':'',
              'base_price':base,'min_price':(base*Decimal('.65')).quantize(Decimal('.01')),
              'max_price':(base*Decimal('1.8')).quantize(Decimal('.01')),'current_price':base,
              'price_unit':'month','price_locked':False,'is_active':True})
            listings.append(obj)
        # Make utilization measurable for seeded listings and keep demo pricing deterministic.
        Listing.objects.filter(pk__in=[x.pk for x in listings]).update(created_at=timezone.now()-timedelta(days=30))
        for listing in listings:
            listing.refresh_from_db(fields=['created_at','current_price','price_updated_at'])
        today=timezone.localdate()
        EventFlag.objects.update_or_create(name='Indore Food Festival',city='Indore',defaults={'start_date':today,'end_date':today,'multiplier':Decimal('1.20')})
        SearchLog.objects.filter(city='Indore',category='parking',searched_at__gte=timezone.now()-timedelta(hours=24)).delete()
        SearchLog.objects.bulk_create([SearchLog(city='Indore',category='parking') for _ in range(36)])
        SearchLog.objects.filter(city='Indore',category='rooms').delete()
        SearchLog.objects.bulk_create([SearchLog(city='Indore',category='rooms') for _ in range(100)])
        PriceHistory.objects.filter(listing__in=listings).delete()
        Listing.objects.filter(pk__in=[x.pk for x in listings]).update(current_price=F('base_price'),price_updated_at=timezone.now()-timedelta(hours=1))
        now=timezone.now()
        Booking.objects.filter(renter=renter,payment_ref='seed-utilization').delete()
        Booking.objects.create(listing=listings[0],renter=renter,start_at=now-timedelta(days=26),end_at=now-timedelta(minutes=2),payment_ref='seed-utilization',price_at_booking=listings[0].base_price,total_amount=listings[0].base_price,status='completed')
        future=now+timedelta(days=3)
        if not Booking.objects.filter(renter=renter,payment_ref='seed-demo').exists():
            for idx in (0,1):
                start=future+timedelta(days=idx)
                Booking.objects.create(listing=listings[idx],renter=renter,start_at=start,end_at=start+timedelta(hours=4),payment_ref='seed-demo',price_at_booking=listings[idx].current_price,total_amount=listings[idx].current_price,status='confirmed')
        from pricing.engine import get_current_price
        for listing in listings:
            listing.refresh_from_db(fields=['current_price','price_updated_at'])
            get_current_price(listing)
        self.stdout.write(self.style.SUCCESS(f'Demo data ready: 2 users, {len(listings)} listings, {PricingRule.objects.count()} pricing rules, event, history and sample bookings.'))

