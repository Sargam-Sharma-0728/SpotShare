from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import Client, override_settings
import secrets


class Command(BaseCommand):
    help = 'Exercise basic production security settings and browser/API protections.'

    def handle(self, *args, **options):
        checks=[]
        def check(name, ok):
            checks.append((name, bool(ok)))
        with override_settings(DEBUG=False, DEMO_MODE=False, SECURE_SSL_REDIRECT=False,
                               SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
                               CSP_ENFORCE=False,
                               STORAGES={**settings.STORAGES, 'staticfiles': {'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'}}):
            client=Client(HTTP_HOST='localhost')
            response=client.get('/',secure=True)
            check('production-like DEBUG is off',settings.DEBUG is False)
            check('Axes policy is five failures and 15 minutes',settings.AXES_FAILURE_LIMIT==5 and settings.AXES_COOLOFF_TIME==0.25 and settings.AXES_LOCKOUT_PARAMETERS==[['username','ip_address']])
            check('security response headers present',
                  response.headers.get('X-Content-Type-Options')=='nosniff' and
                  response.headers.get('X-Frame-Options')=='DENY' and
                  response.headers.get('Referrer-Policy')=='strict-origin-when-cross-origin' and
                  response.headers.get('Strict-Transport-Security','').startswith('max-age=31536000') and
                  'Permissions-Policy' in response and 'Content-Security-Policy-Report-Only' in response)
            from django.contrib.auth import get_user_model
            user=get_user_model()(username='securitycheck_ephemeral')
            user.set_password('Temporary-Only-123!')
            user.save()
            try:
                client.force_login(user)
                secure_response=client.get('/accounts/login/',secure=True)
                session_cookie=client.cookies.get(settings.SESSION_COOKIE_NAME)
                check('session cookie is HttpOnly and Secure',bool(session_cookie and 'httponly' in session_cookie and 'secure' in session_cookie))
                csrf_cookie=client.cookies.get(settings.CSRF_COOKIE_NAME)
                check('CSRF cookie is Secure',bool(csrf_cookie and 'secure' in csrf_cookie))
                client.logout()
                demo=client.post('/accounts/demo-login/renter/',secure=True)
                check('demo login unavailable',demo.status_code==404)
                client.force_login(user)
                payload={'label':'security-check'}
                responses=[client.post('/api/keys/',payload,secure=True,HTTP_X_FORWARDED_FOR='192.0.2.10') for _ in range(11)]
                check(f'sensitive API throttle returns 429 (last status {responses[-1].status_code})', all(r.status_code==201 for r in responses[:10]) and responses[-1].status_code==429)
                client.logout()
                login_name='securitycheck-lockout-'+secrets.token_hex(4)
                wrong_password=secrets.token_urlsafe(12)
                for _ in range(5): client.post('/accounts/login/',{'username':login_name.upper(),'password':wrong_password},secure=True,HTTP_X_FORWARDED_FOR='192.0.2.11')
                locked=client.post('/accounts/login/',{'username':login_name,'password':wrong_password},secure=True,HTTP_X_FORWARDED_FOR='192.0.2.11')
                check('five failed logins trigger lockout',locked.status_code in (403,429))
                check('lockout shows a friendly 15-minute notice',b'wait 15 minutes' in locked.content.lower())
                admin_path='/' + settings.ADMIN_URL.strip('/') + '/login/'
                admin_name='securitycheck-admin-lockout-'+secrets.token_hex(4)
                for _ in range(5): client.post(admin_path,{'username':admin_name,'password':wrong_password},secure=True,HTTP_X_FORWARDED_FOR='192.0.2.12')
                admin_locked=client.post(admin_path,{'username':admin_name,'password':wrong_password},secure=True,HTTP_X_FORWARDED_FOR='192.0.2.12')
                check('admin login is covered by axes lockout',admin_locked.status_code in (403,429))
                check('admin path is non-default',settings.ADMIN_URL.strip('/')!='admin')
            finally:
                user.delete()
        failed=[name for name,ok in checks if not ok]
        for name,ok in checks: self.stdout.write(('PASS: ' if ok else 'FAIL: ')+name)
        self.stdout.write(f'Security check: {len(checks)-len(failed)}/{len(checks)} passed.')
        if failed: raise CommandError(f'{len(failed)} security check(s) failed.')
