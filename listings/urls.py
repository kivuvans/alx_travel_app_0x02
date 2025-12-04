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
