import requests
import json
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
import logging

logger = logging.getLogger(__name__)

class ChapaPaymentService:
    """Service class to handle Chapa API interactions."""
    
    def __init__(self):
        self.secret_key = getattr(settings, 'CHAPA_SECRET_KEY', None)
        self.base_url = getattr(settings, 'CHAPA_BASE_URL', 'https://api.chapa.co/v1')
        
        if not self.secret_key:
            raise ImproperlyConfigured("CHAPA_SECRET_KEY is not set in settings")
    
    def _get_headers(self):
        """Get authorization headers for Chapa API."""
        return {
            'Authorization': f'Bearer {self.secret_key}',
            'Content-Type': 'application/json',
        }
    
    def initialize_payment(self, amount, email, first_name, last_name, tx_ref, 
                          currency='ETB', callback_url=None, return_url=None, 
                          customizations=None):
        """
        Initialize a payment with Chapa.
        
        Args:
            amount: Payment amount
            email: Customer email
            first_name: Customer first name
            last_name: Customer last name
            tx_ref: Unique transaction reference
            currency: Currency code (default: ETB)
            callback_url: URL for payment callback
            return_url: URL to redirect after payment
            customizations: Custom data for payment page
        
        Returns:
            dict: Response from Chapa API
        """
        url = f"{self.base_url}/transaction/initialize"
        
        payload = {
            'amount': str(amount),
            'currency': currency,
            'email': email,
            'first_name': first_name,
            'last_name': last_name,
            'tx_ref': tx_ref,
            'callback_url': callback_url or f"{settings.BASE_URL}/api/payments/verify/",
            'return_url': return_url or f"{settings.BASE_URL}/bookings/success/",
        }
        
        # Add customizations if provided
        if customizations:
            payload['customization'] = customizations
        
        try:
            logger.info(f"Initiating payment with Chapa: {payload}")
            response = requests.post(url, headers=self._get_headers(), json=payload)
            response.raise_for_status()
            
            data = response.json()
            logger.info(f"Chapa payment initialized successfully: {data}")
            
            return {
                'success': True,
                'data': data,
                'checkout_url': data.get('data', {}).get('checkout_url'),
                'transaction_id': data.get('data', {}).get('tx_ref'),
            }
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Chapa API request failed: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'message': 'Failed to initialize payment with Chapa'
            }
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Chapa response: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'message': 'Invalid response from Chapa API'
            }
    
    def verify_payment(self, transaction_id):
        """
        Verify a payment transaction with Chapa.
        
        Args:
            transaction_id: Chapa transaction reference
        
        Returns:
            dict: Verification result
        """
        url = f"{self.base_url}/transaction/verify/{transaction_id}"
        
        try:
            logger.info(f"Verifying payment with Chapa: {transaction_id}")
            response = requests.get(url, headers=self._get_headers())
            response.raise_for_status()
            
            data = response.json()
            logger.info(f"Chapa payment verification result: {data}")
            
            status = data.get('data', {}).get('status')
            is_successful = status == 'success'
            
            return {
                'success': True,
                'data': data,
                'is_successful': is_successful,
                'status': status,
                'message': data.get('message', ''),
            }
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Chapa verification request failed: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'message': 'Failed to verify payment with Chapa'
            }
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Chapa verification response: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'message': 'Invalid verification response from Chapa'
            }
    
    def get_payment_status(self, transaction_id):
        """
        Get the status of a payment.
        This is an alias for verify_payment for semantic clarity.
        """
        return self.verify_payment(transaction_id)