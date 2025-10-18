# file: listings/urls.py

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ListingViewSet,
    BookingViewSet,
    InitiatePaymentView,
    VerifyPaymentView,
)

router = DefaultRouter()
router.register(r'listings', ListingViewSet, basename='listing')
router.register(r'bookings', BookingViewSet, basename='booking')

urlpatterns = [
    path('api/', include(router.urls)),
    path('api/payments/initiate/<uuid:booking_id>/', InitiatePaymentView.as_view(), name='initiate-payment'),
    path('api/payments/verify/<str:transaction_id>/', VerifyPaymentView.as_view(), name='verify-payment'),
]
