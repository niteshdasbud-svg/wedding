from django.conf import settings


def business_info(request):
    """Expose business contact details from settings/env to all templates."""
    return {
        'WHATSAPP_BUSINESS_NUMBER': getattr(settings, 'WHATSAPP_BUSINESS_NUMBER', '919023497313'),
        'BUSINESS_PHONE': getattr(settings, 'BUSINESS_PHONE', '+91 90234 97313'),
        'BUSINESS_EMAIL': getattr(settings, 'BUSINESS_EMAIL', 'info@laxmiprintingpress.com'),
    }
