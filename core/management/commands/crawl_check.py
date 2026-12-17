from pathlib import Path
import re
import shutil
import subprocess
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.handlers.wsgi import WSGIHandler
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test import Client, RequestFactory, override_settings
from urllib.parse import urlsplit
from django.test.utils import setup_test_environment, teardown_test_environment
from listings.models import Listing

class _Rollback(Exception):
    pass

class Command(BaseCommand):
    help = 'Crawl every UI route and validate templates and referenced static assets in a rolled-back transaction.'

    def handle(self, *args, **options):
        setup_test_environment()
        results=[]
        def check(name, ok):
            results.append((name, bool(ok)))
        try:
            try:
                with transaction.atomic():
                    call_command('seed_demo', verbosity=0)
                    owner=get_user_model().objects.get(username='owner_demo')
                    renter=get_user_model().objects.get(username='renter_demo')
                    listing=Listing.objects.filter(owner=owner,is_active=True).first()
                    booking=renter.bookings.first()
                    image_fallback_listings=Listing.objects.filter(owner=owner,title__in=['Weekend visitor parking','Document storage locker','Portable projector kit'])
                    check('seeded mismatched photos are cleared for category illustrations',image_fallback_listings.count()==3 and not image_fallback_listings.exclude(image_url='').exists())
                    proxy={'HTTP_X_FORWARDED_PROTO': 'https'}
                    owner_client=Client(secure=True, **proxy); owner_client.force_login(owner)
                    renter_client=Client(secure=True, **proxy); renter_client.force_login(renter)
                    anon=Client(secure=True, **proxy)
                    cases=[
                      (anon,'/','home.html',200,'Rent any space'),
                      (anon,'/explore/','explore.html',200,'Find your space'),
                      (anon,f'/listings/{listing.id}/','detail.html',200,'detail-root'),
                      (anon,'/accounts/register/','auth.html',200,'Create your account'),
                      (anon,'/accounts/login/','auth.html',200,'Good to see you again'),
                      (owner_client,'/owner/','owner.html',200,'Your dashboard'),
                      (owner_client,'/owner/listings/new/','listing-form.html',200,'List your space'),
                      (owner_client,f'/owner/listings/{listing.id}/edit/','listing-form.html',200,'Edit your listing'),
                      (renter_client,'/bookings/','bookings.html',200,'My bookings'),
                      (renter_client,f'/checkout/{booking.id}/','checkout.html',200,'Review your booking'),
                      (renter_client,'/developer/','developer.html',200,'Developer API'),
                    ]
                    for client,url,template,status,text in cases:
                        response=client.get(url)
                        templates=[t.name for t in response.templates]
                        check(f'{url}: HTTP {response.status_code}',response.status_code==status)
                        check(f'{url}: template {template}',template in templates)
                        check(f'{url}: key text',text.encode() in response.content)
                    anon_nav=anon.get('/')
                    nav_html=lambda response: re.search(rb'<div class="nav-links">(.*?)</div></nav>',response.content,re.S).group(1)
                    anon_nav_html=nav_html(anon_nav)
                    check('logged-out navbar shows Explore, Login, Create account',all(label in anon_nav_html for label in (b'>Explore<',b'>Login<',b'>Create account<')) and b'>Dashboard<' not in anon_nav_html and b'>List your space<' not in anon_nav_html)
                    nav_hrefs=lambda response: re.findall(rb'<a\s+href="([^"]+)"',nav_html(response))
                    check('logged-out navbar exact links',nav_hrefs(anon_nav)==[b'/explore/',b'/accounts/login/',b'/accounts/register/'])
                    renter_nav=renter_client.get('/bookings/')
                    renter_nav_html=nav_html(renter_nav)
                    check('renter navbar shows booking and listing links without owner tools',all(label in renter_nav_html for label in (b'>Explore<',b'>My bookings<',b'>List your space<',b'>renter_demo<',b'>Logout<')) and b'>Dashboard<' not in renter_nav_html and b'>Developer API<' not in renter_nav_html)
                    check('renter navbar exact links',nav_hrefs(renter_nav)==[b'/explore/',b'/bookings/',b'/owner/listings/new/'])
                    owner_nav=owner_client.get('/owner/')
                    owner_nav_html=nav_html(owner_nav)
                    check('owner navbar shows all owner links and active page',all(label in owner_nav_html for label in (b'>Explore<',b'>Dashboard<',b'>List your space<',b'>My bookings<',b'>Developer API<',b'>owner_demo<',b'>Logout<')) and b'aria-current="page"' in owner_nav_html)
                    check('owner navbar exact links',nav_hrefs(owner_nav)==[b'/explore/',b'/owner/',b'/owner/listings/new/',b'/bookings/','/developer/'.encode()])
                    response=anon.get('/owner/')
                    check('/owner/: anonymous redirect with notice and next',response.status_code==302 and '/accounts/login/' in response.url and 'notice=login_required' in response.url and 'next=' in response.url)
                    notice=anon.get(response.url)
                    check('login redirect displays continue notice',notice.status_code==200 and b'Please log in to continue' in notice.content)
                    for protected_path in ('/owner/listings/new/','/bookings/','/developer/','/api/docs/','/api/schema/',f'/checkout/{booking.id}/'):
                        protected_response=anon.get(protected_path)
                        check(f'{protected_path}: anonymous redirect preserves next and notice',protected_response.status_code==302 and '/accounts/login/' in protected_response.url and 'next=' in protected_response.url and 'notice=login_required' in protected_response.url)
                    response=renter_client.get('/owner/')
                    check('/owner/: renter sees friendly upgrade page',response.status_code==200 and b'This area is for owners' in response.content and b'Become an owner' in response.content and b'Back to Explore' in response.content)
                    for client,state in ((renter_client,'renter'),(owner_client,'owner')):
                        for public_path in ('/','/explore/',f'/listings/{listing.id}/'):
                            public_response=client.get(public_path)
                            check(f'{state} remains on public page {public_path}',public_response.status_code==200)
                    check('/owner/: upgrade action uses POST and CSRF',b'action="/accounts/upgrade/"' in response.content and b'name="csrfmiddlewaretoken"' in response.content)
                    with override_settings(DEMO_MODE=True):
                        demo_login_page=anon.get('/accounts/login/')
                        check('DEMO_MODE on shows both demo login buttons',demo_login_page.status_code==200 and b'Try a demo account' in demo_login_page.content and b'Login as demo owner' in demo_login_page.content and b'Login as demo renter' in demo_login_page.content)
                        demo_client=Client(secure=True,HTTP_HOST='localhost',HTTP_X_FORWARDED_PROTO='https',enforce_csrf_checks=True)
                        demo_get=demo_client.get('/accounts/login/')
                        token=demo_client.cookies.get('csrftoken')
                        demo_post=demo_client.post('/accounts/demo-login/owner/',{'csrfmiddlewaretoken':token.value if token else ''},HTTP_X_CSRFTOKEN=token.value if token else '',HTTP_REFERER='https://localhost/accounts/login/')
                        check('demo owner login POST is CSRF protected and succeeds',bool(token and b'name="csrfmiddlewaretoken"' in demo_get.content and demo_post.status_code==302))
                    with override_settings(DEMO_MODE=False):
                        demo_off_page=anon.get('/accounts/login/')
                        demo_off_post=anon.post('/accounts/demo-login/owner/')
                        check('DEMO_MODE off hides buttons and demo endpoint is 404',b'Try a demo account' not in demo_off_page.content and demo_off_post.status_code==404)
                    with override_settings(DEMO_MODE=True):
                        user_model=get_user_model()
                        with patch.object(user_model.objects,'get',side_effect=user_model.DoesNotExist):
                            missing_demo=anon.post('/accounts/demo-login/renter/')
                        check('demo login returns 404 when demo user is missing',missing_demo.status_code==404)
                    health=anon.get('/api/health/')
                    check('/api/health/: database connectivity readiness',health.status_code==200 and b'"status": "ok"' in health.content)
                    home_response=anon.get('/')
                    content_type=home_response.headers.get('Content-Type','').lower()
                    check('/: UTF-8 HTML response', 'text/html' in content_type and 'charset=utf-8' in content_type)
                    base_html=(Path(__file__).resolve().parents[3] / 'templates' / 'base.html').read_text(encoding='utf-8')
                    check('base template declares UTF-8', bool(re.search(r'<meta\s+charset=["\']utf-8["\']',base_html,re.I)))
                    check('landing copy includes Rooms & Flats',b'Rooms &amp; Flats' in home_response.content and b'parking, storage and equipment' not in home_response.content.lower())
                    app_js=(Path(__file__).resolve().parents[3] / 'static' / 'js' / 'app.js').read_text(encoding='utf-8')
                    detail_js=(Path(__file__).resolve().parents[3] / 'static' / 'js' / 'detail.js').read_text(encoding='utf-8')
                    check('book action login link includes notice and next',"notice=login_required" in detail_js and 'encodeURIComponent(location.pathname)' in detail_js)
                    check('price formatter uses Indian grouping and fixed decimals',"toLocaleString('en-IN'" in app_js and 'minimumFractionDigits:whole?0:2' in app_js and 'maximumFractionDigits:whole?0:2' in app_js)
                    if shutil.which('node'):
                        # Execute the actual formatter method in a tiny JS context.
                        js="const money=(v)=>{"+app_js.split('money(v){',1)[1].split('},',1)[0]+"}; console.log([money(990),money(346.5),money(34567.89)].join('|'))"
                        try:
                            price_result=subprocess.run(['node','-e',js],capture_output=True,text=True,encoding='utf-8',timeout=10)
                            check('price formatter output examples',price_result.returncode==0 and price_result.stdout.strip()=='₹990|₹346.50|₹34,567.89')
                        except (OSError,subprocess.TimeoutExpired):
                            check('price formatter output examples',False)
                    static_handler=StaticFilesHandler(WSGIHandler())
                    request_factory=RequestFactory()
                    for page in ('/','/explore/'):
                        page_response=anon.get(page)
                        scripts=re.findall(rb'<script\b[^>]*\bsrc=["\']([^"\']+)',page_response.content,re.I)
                        for source in scripts:
                            src=source.decode('utf-8')
                            parts=urlsplit(src)
                            if parts.scheme or parts.netloc:
                                continue
                            path=parts.path
                            if not path.startswith('/'):
                                path='/'+path
                            static_prefix='/'+settings.STATIC_URL.strip('/')+'/'
                            if not path.startswith(static_prefix):
                                continue
                            check(f'{page}: script cache-busted {path}',bool(parts.query and 'v=' in parts.query))
                            name=path[len(static_prefix):]
                            if settings.DEBUG:
                                script_response=static_handler.get_response(request_factory.get(src))
                                body=b''.join(script_response.streaming_content) if getattr(script_response,'streaming',False) else script_response.content
                                downloaded=script_response.status_code==200
                            else:
                                logical_name=next((logical for logical,hashed in staticfiles_storage.hashed_files.items() if hashed==name),name)
                                try:
                                    with staticfiles_storage.open(logical_name,'rb') as script_file: body=script_file.read()
                                    downloaded=True
                                except (OSError,ValueError,KeyError):
                                    body=b'';downloaded=False
                            check(f'{page}: download {path}',downloaded)
                            check(f'{page}: served script has no stale fallback {path}',b'this.fallback' not in body)
                    logout_get=anon.get('/accounts/logout/')
                    check('/accounts/logout/: GET is rejected',logout_get.status_code==405)
                    for url in ['/accounts/logout/','/accounts/upgrade/']:
                        r=(owner_client if url.endswith('logout/') else renter_client).post(url,{'csrfmiddlewaretoken':'test'})
                        check(f'{url}: POST endpoint',r.status_code in (302,403))
                    templates_dir=Path(__file__).resolve().parents[3] / 'templates'
                    static_dir=Path(__file__).resolve().parents[3] / 'static'
                    text_files=[*templates_dir.rglob('*.html'),*static_dir.rglob('*.js'),*static_dir.rglob('*.css'),*static_dir.rglob('*.svg')]
                    mojibake=[chr(0x00e2),chr(0x00c2),chr(0x00c3)]
                    encoding_ok=True
                    forbidden_ok=True
                    for file in text_files:
                        raw=file.read_bytes()
                        if raw.startswith(b'\xef\xbb\xbf'):
                            encoding_ok=False
                        try:
                            src=raw.decode('utf-8')
                        except UnicodeDecodeError:
                            encoding_ok=False
                            continue
                        if any(marker in src for marker in mojibake):
                            forbidden_ok=False
                        if 'this.fallback' in src:
                            forbidden_ok=False
                    check('templates and static files are UTF-8 without BOM',encoding_ok)
                    check('templates and static files have no mojibake or this.fallback',forbidden_ok)
                    versioned=all(file.read_text(encoding='utf-8').count("{% static '")==file.read_text(encoding='utf-8').count("{% static_version '") for file in templates_dir.rglob('*.html'))
                    check('every local static tag has an mtime cache-buster',versioned)
                    referenced=set()
                    for file in templates_dir.rglob('*.html'):
                        src=file.read_text(encoding='utf-8')
                        referenced.update(re.findall(r"\{%\s*static\s+'([^']+)'\s*%\}",src))
                    for name in sorted(referenced):
                        check(f'static/{name} exists',(static_dir/name).is_file())
                    check('static references discovered',len(referenced)>=6)
                    raise _Rollback()
            except _Rollback:
                pass
        finally:
            teardown_test_environment()
        for name,ok in results:
            self.stdout.write(('PASS: ' if ok else 'FAIL: ')+name)
        failed=sum(not ok for _,ok in results)
        self.stdout.write(f'Crawl check: {len(results)-failed}/{len(results)} passed.')
        if failed:
            from django.core.management.base import CommandError
            raise CommandError(f'{failed} crawl check(s) failed.')
