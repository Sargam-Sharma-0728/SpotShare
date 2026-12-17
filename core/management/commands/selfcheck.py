from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
import secrets
import hashlib
import hmac
from unittest.mock import patch
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test import Client, override_settings
from django.utils import timezone
from accounts.models import UserProfile
from listings.models import Listing
from pricing.models import EventFlag, PricingRule
from pricing.engine import clamp, get_current_price, quote, select_multipliers
from pricing.suggest import suggest_base_price
from bookings.models import Booking
from apikeys.models import APIKey
from payments.models import PaymentOrder

class _Rollback(Exception): pass

class Command(BaseCommand):
    help = 'Verify SpotShare behavior against the selected database, then roll back all fixture writes.'
    def handle(self, *args, **options):
        results=[]
        def check(name, condition):
            results.append((name, None if condition is None else bool(condition)))
        try:
            with override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK,
                    'DEFAULT_THROTTLE_RATES': {'anon':'1000/min','user':'1000/min','sensitive':'1000/min'}}):
                with transaction.atomic():
                    self._run(check)
                    raise _Rollback()
        except _Rollback:
            pass
        for name,ok in results:
            label = 'SKIP' if ok is None else ('PASS' if ok else 'FAIL')
            self.stdout.write(label + ': ' + name)
        bad=[name for name,ok in results if ok is False]
        passed=sum(ok is True for _,ok in results)
        skipped=sum(ok is None for _,ok in results)
        self.stdout.write(self.style.SUCCESS(f'Selfcheck: {passed}/{len(results)} passed; {skipped} skipped.'))
        if bad: raise SystemExit(1)

    def _run(self,check):
        User=get_user_model(); tag=secrets.token_hex(4)
        owner=User.objects.create_user(username='sc_owner_'+tag,password=secrets.token_urlsafe(20))
        renter=User.objects.create_user(username='sc_renter_'+tag,password=secrets.token_urlsafe(20))
        outsider=User.objects.create_user(username='sc_outsider_'+tag,password=secrets.token_urlsafe(20))
        other=User.objects.create_user(username='sc_other_'+tag,password=secrets.token_urlsafe(20))
        UserProfile.objects.filter(user=owner).update(role='owner')
        UserProfile.objects.filter(user=other).update(role='owner')
        now=timezone.now()
        listing=Listing.objects.create(owner=owner,title='Selfcheck '+tag,category='parking',description='check item',address='Test address',city='Selfcheck City',latitude=22.7,longitude=75.8,capacity=1,amenities=[],base_price=Decimal('100'),min_price=Decimal('50'),max_price=Decimal('200'),current_price=Decimal('100'),price_unit='hour')
        one,_=suggest_base_price('Indore','flat',1,1,600,'unfurnished',[])
        two,_=suggest_base_price('Indore','flat',2,2,900,'unfurnished',[])
        three,_=suggest_base_price('Indore','flat',3,3,1300,'unfurnished',[])
        furnished,_=suggest_base_price('Indore','flat',1,1,600,'furnished',[])
        capped,_=suggest_base_price('Indore','flat',3,3,1300,'unfurnished',['pool','gym','lift','ac','security','power backup'])
        check('base suggestion ranks 3BHK above 2BHK above 1BHK',three>two>one)
        check('furnished suggestion exceeds unfurnished',furnished>one)
        check('amenity premiums cap at 30 percent',capped==three*Decimal('1.30'))
        check('engine clamp maximum',clamp(Decimal('250'),Decimal('50'),Decimal('200'))==Decimal('200'))
        check('engine clamp minimum',clamp(Decimal('25'),Decimal('50'),Decimal('200'))==Decimal('50'))
        listing.price_locked=True; listing.current_price=Decimal('123.45'); listing.save()
        check('locked listing price remains unchanged',get_current_price(listing)==Decimal('123.45'))
        listing.price_locked=False; listing.price_updated_at=now-timedelta(hours=1); listing.save()
        PricingRule.objects.create(name='sc-global-'+tag,category=None,factor='time',condition={},multiplier=Decimal('1.10'))
        PricingRule.objects.create(name='sc-category-'+tag,category='parking',factor='time',condition={},multiplier=Decimal('1.30'))
        multipliers,_=select_multipliers(listing,at=now)
        check('category rule wins over global rule',multipliers['time']==Decimal('1.30'))
        month_rule=PricingRule.objects.create(name='sc-month-'+tag,category='rooms',factor='time',condition={'months':[6,7,8]},multiplier=Decimal('1.22'))
        room=Listing.objects.create(owner=owner,title='Selfcheck room '+tag,category='rooms',property_type='flat',bedrooms=2,bathrooms=1,area_sqft=800,furnishing='semi',description='check room',address='Room address',city='Selfcheck City',capacity=1,amenities=[],base_price=Decimal('10000'),min_price=Decimal('5000'),max_price=Decimal('20000'),current_price=Decimal('10000'),price_unit='month')
        summer=timezone.make_aware(__import__('datetime').datetime(2026,6,15,12,0))
        room_mult,_=select_multipliers(room,at=summer)
        check('months condition matches June rule',room_mult['time']==Decimal('1.22'))
        event_day=timezone.localdate(now+timedelta(days=1))
        EventFlag.objects.create(name='SC Event '+tag,city='Selfcheck City',start_date=event_day,end_date=event_day,multiplier=Decimal('1.40'))
        q=quote(listing,now+timedelta(days=1),now+timedelta(days=1,hours=2))
        check('event multiplier applies to quote',q['multipliers']['event']=='1.40')

        client=Client(HTTP_HOST='localhost', secure=not settings.DEBUG,
                      HTTP_X_FORWARDED_PROTO='https' if not settings.DEBUG else 'http')
        protected=client.get('/owner/')
        check('anonymous owner page redirects with login notice and next',protected.status_code==302 and '/accounts/login/' in protected.url and 'next=' in protected.url and 'notice=login_required' in protected.url)
        login_page=client.get(protected.url)
        check('login redirect displays continue notice',login_page.status_code==200 and b'Please log in to continue' in login_page.content)
        register_client=Client(HTTP_HOST='localhost',secure=not settings.DEBUG)
        register_password='Safe-'+secrets.token_urlsafe(16)+'!9'
        register_data={'full_name':'Self Check','email':f'sc-{tag}@example.test','username':'sc-register-'+tag,'password':register_password,'confirm_password':register_password,'role':'renter'}
        registered=register_client.post('/accounts/register/',register_data)
        created_user=User.objects.filter(username=register_data['username']).first()
        check('registration creates and authenticates renter account',registered.status_code==302 and created_user is not None and '_auth_user_id' in register_client.session)
        register_client.logout()
        email_login=register_client.post('/accounts/login/',{'username':register_data['email'].upper(),'password':register_data['password']})
        check('case-insensitive email login succeeds',email_login.status_code==302 and '_auth_user_id' in register_client.session)
        bad_login=register_client.post('/accounts/login/',{'username':register_data['email'],'password':secrets.token_urlsafe(12)})
        check('login failures use a generic message',bad_login.status_code==200 and b'Invalid credentials' in bad_login.content and b'email address' not in bad_login.content.lower())
        unsafe_next=register_client.post('/accounts/login/',{'username':register_data['username'],'password':register_data['password'],'next':'https://evil.example'})
        check('login rejects external next redirects',unsafe_next.status_code==302 and unsafe_next.url=='/')
        renter_profile,_=UserProfile.objects.get_or_create(user=renter)
        renter_profile.role='renter';renter_profile.save(update_fields=['role'])
        client.force_login(renter)
        owner_page=client.get('/owner/')
        check('renter sees friendly owner-only page',owner_page.status_code==200 and b'This area is for owners' in owner_page.content and b'Become an owner' in owner_page.content and b'Back to Explore' in owner_page.content)
        demo_owner=User.objects.filter(username='owner_demo').first() or User.objects.create_user(username='owner_demo',password=secrets.token_urlsafe(20))
        demo_renter=User.objects.filter(username='renter_demo').first() or User.objects.create_user(username='renter_demo',password=secrets.token_urlsafe(20))
        with override_settings(DEMO_MODE=True):
            demo_owner_result=client.post('/accounts/demo-login/owner/',{'next':'/owner/'})
            check('demo owner login works when DEMO_MODE is on',demo_owner_result.status_code==302 and demo_owner_result.url=='/owner/' and '_auth_user_id' in client.session)
            demo_renter_result=client.post('/accounts/demo-login/renter/',{'next':'/bookings/'})
            check('demo renter login works and honors next',demo_renter_result.status_code==302 and demo_renter_result.url=='/bookings/')
        with override_settings(DEMO_MODE=False):
            demo_off=client.post('/accounts/demo-login/owner/')
            check('demo login returns 404 when DEMO_MODE is off',demo_off.status_code==404)
        client.logout()
        payload={'title':'API CRUD '+tag,'category':'parking','description':'API listing','address':'Main road','city':'Selfcheck City','capacity':1,'amenities':[],'base_price':'100.00','min_price':'50.00','max_price':'200.00','price_unit':'hour'}
        response=client.post('/api/listings/',payload,content_type='application/json')
        check('listing create requires authentication',response.status_code in (401,403))
        client.force_login(owner)
        response=client.post('/api/listings/',payload,content_type='application/json')
        created_id=response.data.get('id') if response.status_code==201 else None
        check('owner can create listing',response.status_code==201 and created_id is not None)
        UserProfile.objects.filter(user=outsider).update(role='owner')
        outsider_profile=UserProfile.objects.get(user=outsider)
        outsider=User.objects.get(pk=outsider.pk)
        outsider_client=Client(HTTP_HOST='localhost', secure=not settings.DEBUG,
                               HTTP_X_FORWARDED_PROTO='https' if not settings.DEBUG else 'http')
        outsider_client.force_login(outsider, backend='accounts.backends.EmailOrUsernameBackend')
        foreign_listing=Listing.objects.create(owner=owner,title='Foreign owner fixture '+tag,category='parking',description='ownership check',address='Test address',city='Selfcheck City',capacity=1,base_price=Decimal('100'),min_price=Decimal('50'),max_price=Decimal('200'),current_price=Decimal('100'),price_unit='hour')
        foreign_edit=outsider_client.get(f'/owner/listings/{foreign_listing.id}/edit/')
        outsider_dashboard=outsider_client.get('/api/owner/dashboard/')
        check('another owner cannot edit a foreign listing page',outsider.pk!=foreign_listing.owner_id and foreign_edit.status_code==404)
        check('another owner dashboard contains no foreign listing',outsider.pk!=foreign_listing.owner_id and outsider_dashboard.status_code==200 and not any(row['id']==foreign_listing.id for row in outsider_dashboard.data.get('listings',[])))
        xss_listing=Listing.objects.create(owner=owner,title='<script>alert(1)</script>',category='parking',description='xss test',address='Safe road',city='Selfcheck City',capacity=1,base_price=Decimal('100.00'),min_price=Decimal('50.00'),max_price=Decimal('200.00'),current_price=Decimal('100.00'),price_unit='hour')
        xss_html=client.get(f'/listings/{xss_listing.id}/')
        xss_json=client.get(f'/api/listings/{xss_listing.id}/')
        detail_js=(settings.BASE_DIR/'static'/'js'/'detail.js').read_text(encoding='utf-8')
        check('script-like listing title remains data and is escaped in UI rendering',b'<script>alert(1)</script>' not in xss_html.content and xss_json.data['title']=='<script>alert(1)</script>' and 'S.esc(x.title)' in detail_js)
        client.force_login(renter)
        denied=client.patch(f'/api/listings/{created_id}/',{'title':'Hacked'},content_type='application/json') if created_id else None
        check('non-owner cannot update listing',bool(denied and denied.status_code in (401,403)))
        denied_delete=client.delete(f'/api/listings/{created_id}/') if created_id else None
        check('non-owner cannot delete listing',bool(denied_delete and denied_delete.status_code in (401,403)))
        client.force_login(owner)
        updated=client.patch(f'/api/listings/{created_id}/',{'title':'API CRUD updated '+tag},content_type='application/json') if created_id else None
        check('owner can update listing',bool(updated and updated.status_code==200))
        deleted=client.delete(f'/api/listings/{created_id}/') if created_id else None
        check('owner can soft-delete listing',bool(deleted and deleted.status_code==204 and not Listing.objects.get(pk=created_id).is_active))
        client.logout()

        search=client.get('/api/listings/?city=Selfcheck%20City&category=parking')
        check('search filters city and category',search.status_code==200 and any(x['id']==listing.id for x in search.data.get('results',[])))
        start=timezone.now()+timedelta(days=10)
        end=start+timedelta(hours=2)
        quote_response=client.get('/api/listings/%s/quote/?%s'%(listing.id,urlencode({'start':start.isoformat(),'end':end.isoformat()})))
        check('quote endpoint returns unit price and total',quote_response.status_code==200 and 'unit_price' in quote_response.data and 'total' in quote_response.data)
        suggest_response=client.get('/api/listings/suggest-price/?city=Indore&property_type=flat&bedrooms=2&bathrooms=2&area_sqft=900&furnishing=semi&amenities=pool')
        check('suggest-price endpoint returns price and explanations',suggest_response.status_code==200 and 'base_price' in suggest_response.data and bool(suggest_response.data.get('explanations')))

        client.force_login(renter)
        move_date=(timezone.localdate()+timedelta(days=15)).isoformat()
        month_book=client.post('/api/bookings/',{'listing':room.id,'move_in_date':move_date,'months':2},content_type='application/json')
        month_overlap=client.post('/api/bookings/',{'listing':room.id,'move_in_date':move_date,'months':1},content_type='application/json')
        check('room booking accepts month duration',month_book.status_code==201 and (month_book.data['end_at'][:10] > month_book.data['start_at'][:10]))
        check('room month booking overlap rejected',month_overlap.status_code==409)
        def book(st,en): return client.post('/api/bookings/',{'listing':listing.id,'start_at':st.isoformat(),'end_at':en.isoformat()},content_type='application/json')
        a=book(start,end)
        check('booking happy path',a.status_code==201)
        client.force_login(outsider)
        outsider_bookings=client.get('/api/bookings/')
        outsider_cancel=client.post(f"/api/bookings/{a.data['id']}/cancel/") if a.status_code==201 else None
        outsider_pay=client.post('/payments/demo-confirm/',{'booking_id':a.data['id']},content_type='application/json') if a.status_code==201 else None
        outsider_order=client.post('/payments/create-order/',{'booking_id':a.data['id']},content_type='application/json') if a.status_code==201 else None
        check('another renter cannot read a booking',outsider_bookings.status_code==200 and not any(b['id']==a.data['id'] for b in outsider_bookings.data))
        check('another renter cannot cancel a booking',bool(outsider_cancel and outsider_cancel.status_code==404))
        check('another renter cannot pay for a booking',bool(outsider_pay and outsider_pay.status_code==404))
        check('another renter cannot create a payment order',bool(outsider_order and outsider_order.status_code==404))
        client.force_login(renter)
        overlap=book(start+timedelta(minutes=30),end+timedelta(minutes=30))
        check('overlapping booking rejected with 409',overlap.status_code==409)
        adjacent=book(end,end+timedelta(hours=1))
        check('back-to-back booking is allowed',adjacent.status_code==201)
        cancelled=client.post(f"/api/bookings/{a.data['id']}/cancel/") if a.status_code==201 else None
        freed=book(start,end)
        check('cancelling booking frees the time slot',bool(cancelled and cancelled.status_code==200 and freed.status_code==201))
        owner_booking=client.post('/api/bookings/',{'listing':listing.id,'start_at':(end+timedelta(days=1)).isoformat(),'end_at':(end+timedelta(days=1,hours=1)).isoformat()},content_type='application/json')
        dashboard_denied=client.get('/api/owner/dashboard/')
        check('renter cannot read owner dashboard',dashboard_denied.status_code==403)
        client.force_login(owner)
        own=client.post('/api/bookings/',{'listing':listing.id,'start_at':(end+timedelta(days=2)).isoformat(),'end_at':(end+timedelta(days=2,hours=1)).isoformat()},content_type='application/json')
        check('owner cannot book own listing',own.status_code==400)

        raw='ss_'+secrets.token_urlsafe(25)
        key=APIKey.objects.create(owner=owner,label='selfcheck',key_prefix=raw[:10],key_hash=sha256(raw.encode()).hexdigest(),rate_limit_per_min=1)
        client.force_login(renter)
        renter_keys=client.get('/api/keys/')
        renter_revoke=client.delete('/api/keys/',{'id':key.id},content_type='application/json')
        check('another user cannot list API keys',renter_keys.status_code==200 and not any(row['id']==key.id for row in renter_keys.data))
        check('another user cannot revoke an API key',renter_revoke.status_code==404 and not APIKey.objects.get(pk=key.pk).revoked)
        client.logout()
        valid=client.get('/api/public/listings/',HTTP_X_API_KEY=raw)
        limited=client.get('/api/public/listings/',HTTP_X_API_KEY=raw)
        key.revoked=True; key.save(update_fields=['revoked'])
        revoked=client.get('/api/public/listings/',HTTP_X_API_KEY=raw)
        missing=client.get('/api/public/listings/')
        check('API key accepted',valid.status_code==200)
        check('API key rate limit returns 429',limited.status_code==429)
        check('revoked API key rejected',revoked.status_code==401)
        check('missing API key rejected',missing.status_code==401)

        client.force_login(renter)
        payment_start=timezone.now()+timedelta(days=45)
        def new_payment_booking(offset, expires_at):
            start_at=payment_start+timedelta(hours=offset)
            return Booking.objects.create(listing=listing,renter=renter,start_at=start_at,end_at=start_at+timedelta(hours=1),
                price_at_booking=Decimal('100.00'),total_amount=Decimal('100.00'),expires_at=expires_at)
        with override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET='', RAZORPAY_ENABLED=False):
            demo_booking=new_payment_booking(0,timezone.now()+timedelta(minutes=15))
            demo_order=client.post('/payments/create-order/',{'booking_id':demo_booking.id},content_type='application/json')
            demo_confirm=client.post('/payments/demo-confirm/',{'booking_id':demo_booking.id},content_type='application/json')
            demo_repeat=client.post('/payments/demo-confirm/',{'booking_id':demo_booking.id},content_type='application/json')
            check('demo mode create-order selects demo flow',demo_order.status_code==200 and demo_order.data.get('mode')=='demo')
            check('demo mode confirms booking through payment service',demo_confirm.status_code==200 and demo_booking.__class__.objects.get(pk=demo_booking.pk).status=='confirmed')
            check('demo confirmation is idempotent',demo_repeat.status_code==200 and demo_repeat.data.get('idempotent') is True)
            expired_booking=new_payment_booking(2,timezone.now()-timedelta(seconds=1))
            expired_result=client.post('/payments/demo-confirm/',{'booking_id':expired_booking.id},content_type='application/json')
            cancelled_booking=new_payment_booking(4,timezone.now()+timedelta(minutes=15))
            cancelled_booking.status='cancelled'; cancelled_booking.save(update_fields=['status'])
            cancelled_result=client.post('/payments/demo-confirm/',{'booking_id':cancelled_booking.id},content_type='application/json')
            check('expired payment booking rejected with 409',expired_result.status_code==409 and expired_booking.__class__.objects.get(pk=expired_booking.pk).status=='pending')
            check('cancelled payment booking rejected with 409',cancelled_result.status_code==409)

        razorpay_configured=settings.RAZORPAY_ENABLED
        live_booking=new_payment_booking(6,timezone.now()+timedelta(minutes=15))
        razor_order=PaymentOrder.objects.create(booking=live_booking,razorpay_order_id='order_sc_'+tag,amount_paise=10000)
        payment_id='pay_sc_'+tag
        secret=secrets.token_urlsafe(32)
        valid_signature=hmac.new(secret.encode(),f'{razor_order.razorpay_order_id}|{payment_id}'.encode(),hashlib.sha256).hexdigest()
        with override_settings(RAZORPAY_KEY_ID='rzp_test_selfcheck', RAZORPAY_KEY_SECRET=secret, RAZORPAY_ENABLED=True):
            wrong=client.post('/payments/verify/',{'booking_id':live_booking.id,'razorpay_order_id':razor_order.razorpay_order_id,
                'razorpay_payment_id':payment_id,'razorpay_signature':'bad-signature'},content_type='application/json')
            pending_after_wrong=live_booking.__class__.objects.get(pk=live_booking.pk).status=='pending'
            verified=client.post('/payments/verify/',{'booking_id':live_booking.id,'razorpay_order_id':razor_order.razorpay_order_id,
                'razorpay_payment_id':payment_id,'razorpay_signature':valid_signature},content_type='application/json')
            repeated=client.post('/payments/verify/',{'booking_id':live_booking.id,'razorpay_order_id':razor_order.razorpay_order_id,
                'razorpay_payment_id':payment_id,'razorpay_signature':valid_signature},content_type='application/json')
            check('invalid Razorpay signature returns 400 and keeps booking pending',wrong.status_code==400 and pending_after_wrong)
            check('valid locally generated Razorpay signature confirms booking',verified.status_code==200 and live_booking.__class__.objects.get(pk=live_booking.pk).status=='confirmed')
            check('Razorpay verification is idempotent for the same payment id',repeated.status_code==200 and repeated.data.get('idempotent') is True)
            if razorpay_configured:
                create_booking=new_payment_booking(8,timezone.now()+timedelta(minutes=15))
                with patch('payments.views.razorpay_client') as mock_client:
                    mock_client.return_value.order.create.return_value={'id':'order_sc_create_'+tag}
                    create_result=client.post('/payments/create-order/',{'booking_id':create_booking.id},content_type='application/json')
                check('configured Razorpay create-order returns paise and public key id',create_result.status_code==200 and create_result.data.get('amount')==10000 and create_result.data.get('key_id')=='rzp_test_selfcheck')
            else:
                check('Razorpay create-order skipped because credentials are not configured',None)
