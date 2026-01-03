from django.urls import path
from django.http import JsonResponse

def sample_view(request):
    return JsonResponse({"message": "Welcome to ALX Travel Listings API"})

urlpatterns = [
    path('', sample_view),
]


from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ListingViewSet, BookingViewSet

router = DefaultRouter()
router.register(r'listings', ListingViewSet, basename='listings')
router.register(r'bookings', BookingViewSet, basename='bookings')

urlpatterns = [
    path('', include(router.urls)),
]


from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'properties', views.PropertyViewSet)
router.register(r'bookings', views.BookingViewSet)
router.register(r'payments', views.PaymentViewSet, basename='payment')

urlpatterns = [
    path('', include(router.urls)),
    path('initiate-payment/', views.PaymentInitiationAPIView.as_view(), name='initiate-payment'),
    path('chapa-webhook/', views.chapa_webhook, name='chapa-webhook'),
    path('verify-payment/', views.PaymentViewSet.as_view({'post': 'verify'}), name='payment-verify'),
]