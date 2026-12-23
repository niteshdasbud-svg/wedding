import logging
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _get_recipient_list():
    recipient = getattr(settings, 'ADMIN_NOTIFICATION_EMAIL', '') or getattr(settings, 'BUSINESS_EMAIL', '')
    return [recipient] if recipient else []


def notify_new_enquiry(enquiry):
    """Send an email notification to staff when a new wedding card enquiry is submitted."""
    recipients = _get_recipient_list()
    if not recipients:
        return

    subject = f"[Laxmi Printing Press] New Quotation Enquiry #{enquiry.enquiry_number}"
    item_lines = [
        f"- {item.card_name} (ID: {item.card_id_snapshot}) x {item.quantity} pcs = Rs. {item.item_total}"
        for item in enquiry.items.all()
    ]
    body = "\n".join([
        f"New Wedding Card Enquiry Received: #{enquiry.enquiry_number}",
        "",
        f"Customer: {enquiry.customer_name}",
        f"Phone: {enquiry.customer_phone}",
        f"Email: {enquiry.customer_email or '-'}",
        f"Wedding Date: {enquiry.wedding_date or '-'}",
        f"City: {enquiry.event_city or '-'}",
        f"Total Cards: {enquiry.total_quantity}",
        f"Estimated Total: Rs. {enquiry.estimated_total}",
        "",
        "Selected Cards:",
        *item_lines,
        "",
        f"Message: {enquiry.customer_message or '-'}",
    ])
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@laxmiprintingpress.com'),
            recipient_list=recipients,
            fail_silently=True,
        )
    except Exception as exc:
        logger.warning("Failed to send enquiry email notification: %s", exc)


def notify_new_contact(contact):
    """Send an email notification to staff when a contact form message is submitted."""
    recipients = _get_recipient_list()
    if not recipients:
        return

    subject = f"[Laxmi Printing Press] New Contact Message from {contact.name}"
    body = "\n".join([
        "New Contact Form Message Received:",
        "",
        f"Name: {contact.name}",
        f"Email: {contact.email}",
        f"Phone: {contact.phone or '-'}",
        f"Subject: {contact.subject or '-'}",
        "",
        "Message:",
        contact.message,
    ])
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@laxmiprintingpress.com'),
            recipient_list=recipients,
            fail_silently=True,
        )
    except Exception as exc:
        logger.warning("Failed to send contact email notification: %s", exc)
