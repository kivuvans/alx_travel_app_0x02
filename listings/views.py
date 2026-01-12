from rest_framework import viewsets
from .models import Listing, Booking
from .serializers import ListingSerializer, BookingSerializer

class ListingViewSet(viewsets.ModelViewSet):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer



from rest_framework import viewsets, status, generics
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
import logging

from .models import Booking, Payment, Property
from .serializers import (
    BookingSerializer, 
    PaymentSerializer, 
    PaymentInitiationSerializer,
    PropertySerializer
)
from .services.chapa_service import ChapaPaymentService
from .tasks import send_payment_confirmation_email

logger = logging.getLogger(__name__)

class PropertyViewSet(viewsets.ModelViewSet):
    """ViewSet for Property model."""
    queryset = Property.objects.all()
    serializer_class = PropertySerializer
    permission_classes = [IsAuthenticated]

class BookingViewSet(viewsets.ModelViewSet):
    """ViewSet for Booking model."""
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Return only bookings for the current user."""
        return self.queryset.filter(user=self.request.user)
    
    def perform_create(self, serializer):
        """Create a booking and initiate payment."""
        booking = serializer.save(user=self.request.user)
        
        # Create payment record
        payment = Payment.objects.create(
            booking=booking,
            amount=booking.total_price,
            currency='ETB',
            status='pending'
        )
        
        logger.info(f"Created payment {payment.id} for booking {booking.id}")
        
        # Return the booking with payment info
        return booking
    
    @action(detail=True, methods=['post'])
    def initiate_payment(self, request, pk=None):
        """Initiate payment for a booking."""
        booking = self.get_object()
        
        # Check if payment already exists
        if hasattr(booking, 'payment'):
            payment = booking.payment
            if payment.is_successful:
                return Response(
                    {'error': 'Payment already completed'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            # Create payment if doesn't exist
            payment = Payment.objects.create(
                booking=booking,
                amount=booking.total_price,
                currency='ETB',
                status='pending'
            )
        
        # Initialize payment with Chapa
        chapa_service = ChapaPaymentService()
        
        # Prepare transaction reference
        tx_ref = f"chapa-{payment.id}"
        
        # Get user info
        user = booking.user
        
        # Initialize payment
        result = chapa_service.initialize_payment(
            amount=float(payment.amount),
            email=user.email,
            first_name=user.first_name or 'Customer',
            last_name=user.last_name or 'User',
            tx_ref=tx_ref,
            currency=payment.currency,
            callback_url=request.build_absolute_uri(
                reverse('payment-webhook')
            ),
            return_url=request.build_absolute_uri(
                f"/bookings/{booking.id}/payment/success/"
            ),
            customizations={
                'title': 'ALX Travel Booking',
                'description': f'Booking for {booking.property.name}',
                'logo': request.build_absolute_uri('/static/logo.png'),
            }
        )
        
        if result['success']:
            # Update payment with Chapa info
            payment.chapa_transaction_id = tx_ref
            payment.chapa_checkout_url = result['checkout_url']
            payment.status = 'processing'
            payment.metadata = result['data']
            payment.save()
            
            return Response({
                'success': True,
                'message': 'Payment initiated successfully',
                'checkout_url': result['checkout_url'],
                'payment_id': str(payment.id),
                'transaction_id': tx_ref,
            })
        else:
            # Update payment status to failed
            payment.status = 'failed'
            payment.metadata = {'error': result.get('error')}
            payment.save()
            
            return Response({
                'success': False,
                'error': result.get('message', 'Payment initiation failed'),
                'details': result.get('error'),
            }, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def payment_status(self, request, pk=None):
        """Get payment status for a booking."""
        booking = self.get_object()
        
        if not hasattr(booking, 'payment'):
            return Response(
                {'error': 'No payment found for this booking'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        payment = booking.payment
        serializer = PaymentSerializer(payment)
        
        return Response(serializer.data)


class PaymentViewSet(viewsets.ViewSet):
    """ViewSet for payment operations."""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['post'])
    def verify(self, request):
        """Verify a payment (called by Chapa webhook)."""
        # Chapa sends data as form-encoded or JSON
        data = request.data
        
        transaction_id = data.get('tx_ref')
        chapa_transaction_id = data.get('chapa_transaction_id')
        status_from_chapa = data.get('status')
        
        if not transaction_id and not chapa_transaction_id:
            return Response(
                {'error': 'Transaction ID is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Find the payment
        try:
            if transaction_id and transaction_id.startswith('chapa-'):
                payment_id = transaction_id.replace('chapa-', '')
                payment = Payment.objects.get(id=payment_id)
            else:
                # Try to find by chapa_transaction_id
                payment = Payment.objects.get(
                    chapa_transaction_id=chapa_transaction_id or transaction_id
                )
        except Payment.DoesNotExist:
            logger.error(f"Payment not found for transaction: {transaction_id}")
            return Response(
                {'error': 'Payment not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Verify with Chapa API
        chapa_service = ChapaPaymentService()
        verification_result = chapa_service.verify_payment(
            payment.chapa_transaction_id
        )
        
        if verification_result['success']:
            if verification_result['is_successful']:
                # Payment successful
                payment.status = 'completed'
                payment.completed_at = timezone.now()
                payment.metadata['verification_response'] = verification_result['data']
                payment.save()
                
                # Update booking status
                booking = payment.booking
                booking.status = 'confirmed'
                booking.save()
                
                # Send confirmation email asynchronously
                send_payment_confirmation_email.delay(
                    payment.id,
                    request.user.email
                )
                
                logger.info(f"Payment {payment.id} verified successfully")
                
                return Response({
                    'success': True,
                    'message': 'Payment verified successfully',
                    'payment_id': str(payment.id),
                    'booking_id': str(booking.id),
                })
            else:
                # Payment failed
                payment.status = 'failed'
                payment.metadata['verification_response'] = verification_result['data']
                payment.save()
                
                logger.warning(f"Payment {payment.id} verification failed")
                
                return Response({
                    'success': False,
                    'message': 'Payment verification failed',
                    'status': verification_result['status'],
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            # Verification failed
            payment.status = 'failed'
            payment.metadata['verification_error'] = verification_result.get('error')
            payment.save()
            
            logger.error(f"Payment {payment.id} verification error: {verification_result.get('error')}")
            
            return Response({
                'success': False,
                'message': 'Failed to verify payment',
                'error': verification_result.get('error'),
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([AllowAny])
def chapa_webhook(request):
    """
    Webhook endpoint for Chapa payment notifications.
    This is called by Chapa when payment status changes.
    """
    # Verify webhook signature (if Chapa provides one)
    # For simplicity, we'll trust the webhook for now
    # In production, verify the signature
    
    data = request.data
    logger.info(f"Chapa webhook received: {data}")
    
    event = data.get('event')
    transaction_id = data.get('tx_ref')
    
    if event == 'charge.success':
        # Payment successful
        try:
            if transaction_id and transaction_id.startswith('chapa-'):
                payment_id = transaction_id.replace('chapa-', '')
                payment = Payment.objects.get(id=payment_id)
            else:
                payment = Payment.objects.get(chapa_transaction_id=transaction_id)
            
            payment.status = 'completed'
            payment.completed_at = timezone.now()
            payment.metadata['webhook_data'] = data
            payment.save()
            
            # Update booking status
            booking = payment.booking
            booking.status = 'confirmed'
            booking.save()
            
            # Send confirmation email
            send_payment_confirmation_email.delay(
                payment.id,
                booking.user.email
            )
            
            logger.info(f"Webhook: Payment {payment.id} completed successfully")
            
            return Response({'status': 'success'})
            
        except Payment.DoesNotExist:
            logger.error(f"Webhook: Payment not found for {transaction_id}")
            return Response({'error': 'Payment not found'}, status=404)
    
    elif event in ['charge.failed', 'charge.cancelled']:
        # Payment failed or cancelled
        try:
            payment = Payment.objects.get(chapa_transaction_id=transaction_id)
            payment.status = 'failed'
            payment.metadata['webhook_data'] = data
            payment.save()
            
            logger.info(f"Webhook: Payment {payment.id} failed")
            
            return Response({'status': 'failed'})
            
        except Payment.DoesNotExist:
            logger.error(f"Webhook: Payment not found for {transaction_id}")
            return Response({'error': 'Payment not found'}, status=404)
    
    return Response({'status': 'ignored'})


class PaymentInitiationAPIView(APIView):
    """API view to initiate payment for a booking."""
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        serializer = PaymentInitiationSerializer(data=request.data)
        if serializer.is_valid():
            booking_id = serializer.validated_data['booking_id']
            
            try:
                booking = Booking.objects.get(id=booking_id, user=request.user)
            except Booking.DoesNotExist:
                return Response(
                    {'error': 'Booking not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Check if payment already exists
            if hasattr(booking, 'payment'):
                payment = booking.payment
                if payment.is_successful:
                    return Response(
                        {'error': 'Payment already completed'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            else:
                # Create payment
                payment = Payment.objects.create(
                    booking=booking,
                    amount=booking.total_price,
                    currency='ETB',
                    status='pending'
                )
            
            # Initialize payment with Chapa
            chapa_service = ChapaPaymentService()
            
            tx_ref = f"chapa-{payment.id}"
            
            result = chapa_service.initialize_payment(
                amount=float(payment.amount),
                email=request.user.email,
                first_name=request.user.first_name or 'Customer',
                last_name=request.user.last_name or 'User',
                tx_ref=tx_ref,
                currency=payment.currency,
                callback_url=request.build_absolute_uri(
                    reverse('chapa-webhook')
                ),
                return_url=request.build_absolute_uri(
                    f"/bookings/{booking.id}/payment-success/"
                ),
            )
            
            if result['success']:
                payment.chapa_transaction_id = tx_ref
                payment.chapa_checkout_url = result['checkout_url']
                payment.status = 'processing'
                payment.metadata = result['data']
                payment.save()
                
                return Response({
                    'success': True,
                    'message': 'Payment initiated successfully',
                    'checkout_url': result['checkout_url'],
                    'payment_id': str(payment.id),
                })
            else:
                payment.status = 'failed'
                payment.metadata = {'error': result.get('error')}
                payment.save()
                
                return Response({
                    'success': False,
                    'error': result.get('message', 'Payment initiation failed'),
                }, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    

    from listings.tasks import send_booking_confirmation

def perform_create(self, serializer):
    booking = serializer.save()
    send_booking_confirmation.delay(
        booking.user.email,
        booking.id
    )
