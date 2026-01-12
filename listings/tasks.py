from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.html import strip_tags
import logging
from .models import Payment

logger = logging.getLogger(__name__)

@shared_task
def send_payment_confirmation_email(payment_id, recipient_email):
    """
    Send payment confirmation email asynchronously.
    """
    try:
        payment = Payment.objects.get(id=payment_id)
        booking = payment.booking
        
        subject = f"Payment Confirmation - Booking {booking.booking_reference}"
        
        # Prepare email context
        context = {
            'booking': booking,
            'payment': payment,
            'property': booking.property,
            'user': booking.user,
        }
        
        # Render HTML email
        html_message = render_to_string('emails/payment_confirmation.html', context)
        plain_message = strip_tags(html_message)
        
        # Send email
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            html_message=html_message,
            fail_silently=False,
        )
        
        logger.info(f"Payment confirmation email sent for payment {payment_id}")
        
        return f"Email sent successfully to {recipient_email}"
        
    except Payment.DoesNotExist:
        logger.error(f"Payment {payment_id} not found for email sending")
        return f"Payment {payment_id} not found"
    except Exception as e:
        logger.error(f"Failed to send payment confirmation email: {str(e)}")
        return f"Failed to send email: {str(e)}"

        from celery import shared_task
from django.core.mail import send_mail

@shared_task
def send_booking_confirmation(email, booking_id):
    send_mail(
        subject='Booking Confirmation',
        message=f'Your booking #{booking_id} was successful.',
        from_email=None,
        recipient_list=[email],
        fail_silently=False,
    )
