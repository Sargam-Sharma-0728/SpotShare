"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from core.web import page, register, login_view, logout_view, upgrade_owner, demo_login, login_required_notice

urlpatterns = [
    path('', page, {'template': 'home.html'}, name='home'),
    path('explore/', page, {'template': 'explore.html'}, name='explore'),
    path('listings/<int:pk>/', page, {'template': 'detail.html'}, name='listing-detail'),
    path('accounts/register/', register, name='register'),
    path('accounts/login/', login_view, name='login'),
    path('accounts/demo-login/<str:role>/', demo_login, name='demo-login'),
    path('accounts/logout/', logout_view, name='logout'),
    path('accounts/upgrade/', upgrade_owner, name='upgrade-owner'),
    path('owner/', page, {'template': 'owner.html', 'owner_only': True}, name='owner'),
    path('owner/listings/new/', page, {'template': 'listing-form.html', 'owner_only': True}, name='listing-new'),
    path('owner/listings/<int:pk>/edit/', page, {'template': 'listing-form.html', 'owner_only': True}, name='listing-edit'),
    path('bookings/', page, {'template': 'bookings.html', 'login_required': True}, name='bookings'),
    path('checkout/<int:pk>/', page, {'template': 'checkout.html', 'login_required': True}, name='checkout'),
    path('developer/', page, {'template': 'developer.html', 'login_required': True}, name='developer'),
    path('api/', include('core.urls')),
    path('payments/', include('payments.urls')),
    path(settings.ADMIN_URL, admin.site.urls),
    path('api/schema/', login_required_notice(SpectacularAPIView.as_view()), name='schema'),
    path('api/docs/', login_required_notice(SpectacularSwaggerView.as_view(url_name='schema')), name='swagger-ui'),
]

handler404 = 'core.web.not_found'
handler500 = 'core.web.server_error'
