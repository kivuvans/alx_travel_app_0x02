from rest_framework import serializers
from .models import Listing, Booking, Review

class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = "__all__"


class BookingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = "__all__"


class ListingSerializer(serializers.ModelSerializer):
    bookings = BookingSerializer(many=True, read_only=True)
    reviews = ReviewSerializer(many=True, read_only=True)

    class Meta:
        model = Listing
        fields = "__all__"


from rest_framework import serializers
from .models import Booking, Payment, Property
from django.contrib.auth.models import User

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name']

class PropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = '__all__'

class BookingSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    property = PropertySerializer(read_only=True)
    property_id = serializers.UUIDField(write_only=True)
    booking_reference = serializers.CharField(read_only=True)
    
    class Meta:
        model = Booking
        fields = [
            'id', 'user', 'property', 'property_id', 
            'check_in', 'check_out', 'guests', 'total_price',
            'status', 'created_at', 'updated_at', 'booking_reference'
        ]
        read_only_fields = ['user', 'status', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        property_id = validated_data.pop('property_id')
        property = Property.objects.get(id=property_id)
        
        # Calculate total price (simplified)
        nights = (validated_data['check_out'] - validated_data['check_in']).days
        total_price = property.price_per_night * nights * validated_data['guests']
        
        booking = Booking.objects.create(
            property=property,
            total_price=total_price,
            **validated_data
        )
        return booking

class PaymentSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source='booking.booking_reference', read_only=True)
    property_name = serializers.CharField(source='booking.property.name', read_only=True)
    
    class Meta:
        model = Payment
        fields = [
            'id', 'booking', 'booking_reference', 'property_name',
            'amount', 'currency', 'chapa_transaction_id',
            'chapa_checkout_url', 'status', 'initiated_at',
            'completed_at', 'reference', 'is_successful'
        ]
        read_only_fields = [
            'id', 'booking_reference', 'property_name',
            'chapa_transaction_id', 'chapa_checkout_url',
            'status', 'initiated_at', 'completed_at', 
            'reference', 'is_successful'
        ]

class PaymentInitiationSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()