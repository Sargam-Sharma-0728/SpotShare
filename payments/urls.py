from django.urls import path
from .views import CreateOrder, DemoConfirm, VerifyPayment

urlpatterns = [
    path('create-order/', CreateOrder.as_view(), name='payments-create-order'),
    path('verify/', VerifyPayment.as_view(), name='payments-verify'),
    path('demo-confirm/', DemoConfirm.as_view(), name='payments-demo-confirm'),
]
