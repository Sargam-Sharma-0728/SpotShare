from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import ListingViewSet, BookingListCreate, BookingCancel, Dashboard, Keys, PublicListings, home
from .web import health

router=DefaultRouter()
router.register('listings',ListingViewSet,basename='listing')
urlpatterns=[
    path('health/',health,name='health'),
    path('',home),
    path('',include(router.urls)),
    path('bookings/',BookingListCreate.as_view(),name='bookings'),
    path('bookings/<int:pk>/cancel/',BookingCancel.as_view(),name='booking-cancel'),
    path('owner/dashboard/',Dashboard.as_view(),name='owner-dashboard'),
    path('keys/',Keys.as_view(),name='api-keys'),
    path('public/listings/',PublicListings.as_view(),name='public-listings'),
]
