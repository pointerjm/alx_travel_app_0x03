from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings


@shared_task
def send_booking_confirmation_email(user_email, listing_name, start_date, end_date, total_price):
    """
    Send a booking confirmation email asynchronously.
    """
    subject = "Your Booking Confirmation - ALX Travel"
    message = (
        f"Thank you for your booking!\n\n"
        f"Listing: {listing_name}\n"
        f"Check-in: {start_date}\n"
        f"Check-out: {end_date}\n"
        f"Total Price: ${total_price}\n\n"
        f"We’re excited to host you!\n\n"
        f"– The ALX Travel Team"
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user_email],
        fail_silently=False,
    )

    return f"Confirmation email sent to {user_email}"
