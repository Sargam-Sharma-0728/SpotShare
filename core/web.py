from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods, require_POST
from accounts.models import UserProfile
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.http import Http404
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.cache import cache
from django.http import HttpResponse
from functools import wraps
from urllib.parse import urlencode

def _safe_next(request, value, default='/'):
    return value if value and url_has_allowed_host_and_scheme(value, allowed_hosts={request.get_host()}, require_https=request.is_secure()) else default

def login_required_notice(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            query=urlencode({'next':request.get_full_path(),'notice':'login_required'})
            return redirect('/accounts/login/?'+query)
        return view_func(request, *args, **kwargs)
    return wrapped

def page(request, template, owner_only=False, login_required=False, pk=None):
    if login_required and not request.user.is_authenticated:
        from urllib.parse import urlencode
        return redirect('/accounts/login/?' + urlencode({'next': request.get_full_path(), 'notice': 'login_required'}))
    if owner_only:
        if not request.user.is_authenticated:
            from urllib.parse import urlencode
            return redirect('/accounts/login/?' + urlencode({'next': request.get_full_path(), 'notice': 'login_required'}))
        if not hasattr(request.user, 'profile') or request.user.profile.role != 'owner':
            return render(request, 'errors/owner-required.html', status=200)
        if template == 'listing-form.html' and pk:
            from listings.models import Listing
            if not Listing.objects.filter(pk=pk, owner=request.user).exists():
                raise Http404
    return render(request, template, {'page_id': pk or '', 'razorpay_enabled': settings.RAZORPAY_ENABLED,
                                      'razorpay_key_id': settings.RAZORPAY_KEY_ID if settings.RAZORPAY_ENABLED else ''})

def health(request):
    try:
        connection.ensure_connection()
        healthy = connection.is_usable()
    except Exception:
        healthy = False
    return JsonResponse({'status': 'ok' if healthy else 'unavailable'}, status=200 if healthy else 503)

@require_http_methods(['GET', 'POST'])
def register(request):
    if request.method == 'POST':
        ip = request.META.get('REMOTE_ADDR', 'unknown')
        key = f'spotshare-register:{ip}'
        if cache.get(key, 0) >= 10:
            return HttpResponse('Too many registration attempts. Please try again shortly.', status=429)
        try: cache.add(key, 0, 60); cache.incr(key)
        except ValueError: cache.set(key, 1, 60)
    errors = {}
    values = {'full_name': '', 'email': '', 'username': '', 'role': 'renter'}
    if request.method == 'POST':
        values = {key: request.POST.get(key, '').strip() for key in values}
        full_name, email, username = values['full_name'], values['email'], values['username']
        if not username and '@' in email:
            username = email.split('@', 1)[0].lower()
            values['username'] = username
        password = request.POST.get('password', '')
        confirm = request.POST.get('confirm_password', '')
        role = request.POST.get('role', 'renter')
        User = get_user_model()
        if not full_name or len(full_name) > 150: errors['full_name'] = 'Enter your name (up to 150 characters).'
        try:
            validate_email(email)
            if len(email) > 254: raise ValidationError('Email address is too long.')
        except ValidationError: errors['email'] = 'Enter a valid email address (up to 254 characters).'
        if not errors.get('email') and User.objects.filter(email__iexact=email).exists(): errors['email'] = 'An account with this email already exists.'
        if not username or len(username) > 150: errors['username'] = 'Enter a username (up to 150 characters).'
        elif User.objects.filter(username__iexact=username).exists(): errors['username'] = 'That username is already in use.'
        if role not in ('renter', 'owner'): errors['role'] = 'Choose renter or owner.'
        if password != confirm: errors['confirm_password'] = 'Passwords do not match.'
        try: validate_password(password, User(username=username or None, email=email))
        except ValidationError as exc: errors['password'] = ' '.join(exc.messages)
        if not errors:
            first, _, last = full_name.partition(' ')
            user = User.objects.create_user(username=username, email=email.lower(), first_name=first, last_name=last, password=password)
            UserProfile.objects.update_or_create(user=user, defaults={'role': role})
            login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
            return redirect(_safe_next(request, request.POST.get('next') or request.GET.get('next'), '/owner/' if role == 'owner' else '/'))
    return render(request, 'auth.html', {'mode': 'register', 'errors': errors, 'values': values,
                                         'next': _safe_next(request, request.GET.get('next'), '')})

@require_http_methods(['GET', 'POST'])
def login_view(request):
    error = ''
    if request.method == 'POST':
        user = authenticate(request, username=request.POST.get('username', ''), password=request.POST.get('password', ''))
        if user:
            login(request, user)
            return redirect(_safe_next(request, request.POST.get('next') or request.GET.get('next'), '/'))
        error = 'Invalid credentials.'
    return render(request, 'auth.html', {'mode': 'login', 'error': error, 'next': request.GET.get('next', ''),
                                         'login_notice': request.GET.get('notice') == 'login_required',
                                         'demo_mode': settings.DEMO_MODE})

@require_POST
def demo_login(request, role):
    if not settings.DEMO_MODE or role not in ('owner', 'renter'):
        raise Http404
    try:
        user = get_user_model().objects.get(username=f'{role}_demo')
    except get_user_model().DoesNotExist:
        raise Http404
    login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
    default = '/owner/' if role == 'owner' else '/'
    return redirect(_safe_next(request, request.POST.get('next'), default))

@require_POST
def logout_view(request):
    logout(request)
    return redirect('/')

@login_required
@require_POST
def upgrade_owner(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    profile.role = 'owner'
    profile.save(update_fields=['role'])
    messages.success(request, 'Your account is now an owner account.')
    return redirect('/owner/')

def not_found(request, exception):
    return render(request, 'errors/404.html', status=404)

def server_error(request):
    return render(request, 'errors/500.html', status=500)
