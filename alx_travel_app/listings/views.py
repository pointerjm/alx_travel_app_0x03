# file: listings/views.py

from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.conf import settings
import requests
from .models import Listing, Booking, Payment
from .serializers import ListingSerializer, BookingSerializer
from .tasks import send_booking_confirmation_email  # ✅ Celery email task import


class ListingViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Listing objects with CRUD operations.
    """
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return listings, filtered by owner for non-admin users."""
        if self.request.user.is_staff:
            return Listing.objects.all()
        return Listing.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        """Automatically set the owner to the authenticated user."""
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        """Ensure only the owner or admin can update a listing."""
        if self.request.user.is_staff or self.get_object().owner == self.request.user:
            serializer.save()
        else:
            return Response(
                {"detail": "You do not have permission to edit this listing."},
                status=status.HTTP_403_FORBIDDEN
            )

    def perform_destroy(self, instance):
        """Ensure only the owner or admin can delete a listing."""
        if self.request.user.is_staff or instance.owner == self.request.user:
            instance.delete()
        else:
            return Response(
                {"detail": "You do not have permission to delete this listing."},
                status=status.HTTP_403_FORBIDDEN
            )


class BookingViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Booking objects with CRUD operations.
    """
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return bookings, filtered by user for non-admin users."""
        if self.request.user.is_staff:
            return Booking.objects.all()
        return Booking.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        """
        Automatically set the user to the authenticated user,
        calculate total_price, and send confirmation email asynchronously.
        """
        listing = serializer.validated_data['listing']
        start_date = serializer.validated_data['start_date']
        end_date = serializer.validated_data['end_date']

        nights = (end_date - start_date).days
        if nights <= 0:
            return Response(
                {"detail": "End date must be after start date."},
                status=status.HTTP_400_BAD_REQUEST
            )

        total_price = nights * listing.price_per_night
        booking = serializer.save(user=self.request.user, total_price=total_price)

        # ✅ Trigger Celery background task for sending booking confirmation email
        send_booking_confirmation_email.delay(
            user_email=self.request.user.email,
            listing_name=listing.title,
            start_date=str(start_date),
            end_date=str(end_date),
            total_price=total_price,
        )

    def perform_update(self, serializer):
        """Ensure only the user who made the booking or admin can update it."""
        booking = self.get_object()
        if self.request.user.is_staff or booking.user == self.request.user:
            listing = serializer.validated_data.get('listing', booking.listing)
            start_date = serializer.validated_data.get('start_date', booking.start_date)
            end_date = serializer.validated_data.get('end_date', booking.end_date)

            nights = (end_date - start_date).days
            if nights <= 0:
                return Response(
                    {"detail": "End date must be after start date."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            total_price = nights * listing.price_per_night
            serializer.save(total_price=total_price)
        else:
            return Response(
                {"detail": "You do not have permission to edit this booking."},
                status=status.HTTP_403_FORBIDDEN
            )

    def perform_destroy(self, instance):
        """Ensure only the user who made the booking or admin can delete it."""
        if self.request.user.is_staff or instance.user == self.request.user:
            instance.delete()
        else:
            return Response(
                {"detail": "You do not have permission to delete this booking."},
                status=status.HTTP_403_FORBIDDEN
            )


class InitiatePaymentView(APIView):
    """Initiate payment via Chapa API."""
    permission_classes = [IsAuthenticated]

    def post(self, request, booking_id):
        try:
            booking = Booking.objects.get(booking_id=booking_id, user=request.user)
        except Booking.DoesNotExist:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)

        payload = {
            "amount": str(booking.total_price),
            "currency": "ETB",
            "email": request.user.email,
            "first_name": request.user.username,
            "tx_ref": f"tx-{booking.booking_id}",
            "callback_url": "http://localhost:8000/api/payments/verify/",
        }

        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
            "Content-Type": "application/json",
        }

        response = requests.post(
            f"{settings.CHAPA_BASE_URL}/transaction/initialize",
            json=payload,
            headers=headers,
            timeout=10,
        )

        data = response.json()

        if response.status_code == 200 and data.get("status") == "success":
            payment, created = Payment.objects.get_or_create(
                booking=booking,
                defaults={
                    "amount": booking.total_price,
                    "transaction_id": data["data"]["tx_ref"],
                    "status": "Pending",
                }
            )
            payment.transaction_id = data["data"]["tx_ref"]
            payment.save()

            return Response({
                "payment_url": data["data"]["checkout_url"],
                "transaction_id": payment.transaction_id,
                "status": "Pending"
            }, status=status.HTTP_200_OK)
        else:
            return Response({"error": "Failed to initialize payment", "details": data}, status=status.HTTP_400_BAD_REQUEST)


class VerifyPaymentView(APIView):
    """Verify payment status via Chapa API."""
    permission_classes = [IsAuthenticated]

    def get(self, request, transaction_id):
        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
        }

        response = requests.get(
            f"{settings.CHAPA_BASE_URL}/transaction/verify/{transaction_id}",
            headers=headers,
            timeout=10,
        )

        data = response.json()

        try:
            payment = Payment.objects.get(transaction_id=transaction_id)
        except Payment.DoesNotExist:
            return Response({"detail": "Payment not found."}, status=status.HTTP_404_NOT_FOUND)

        if data.get("status") == "success" and data["data"]["status"] == "success":
            payment.status = "Completed"
        else:
            payment.status = "Failed"

        payment.save()

        return Response({
            "booking_id": payment.booking.booking_id,
            "transaction_id": transaction_id,
            "status": payment.status,
        }, status=status.HTTP_200_OK)
