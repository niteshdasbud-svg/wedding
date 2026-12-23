from django import template
from django.db.models import Sum
from cards.models import WeddingCard, WeddingCardEnquiry, ContactEnquiry, Category

register = template.Library()


@register.simple_tag
def get_admin_dashboard_stats():
    total_cards = WeddingCard.objects.count()
    available_cards = WeddingCard.objects.filter(is_available=True).count()
    total_categories = Category.objects.filter(is_active=True).count()

    total_enquiries = WeddingCardEnquiry.objects.count()
    new_enquiries = WeddingCardEnquiry.objects.filter(status='new').count()
    confirmed_orders = WeddingCardEnquiry.objects.filter(status__in=['confirmed', 'completed']).count()
    pipeline_sum = WeddingCardEnquiry.objects.aggregate(total=Sum('estimated_total'))['total'] or 0

    pending_contact = ContactEnquiry.objects.filter(status='new').count()
    recent_enquiries = WeddingCardEnquiry.objects.order_by('-created_at')[:5]

    return {
        'total_cards': total_cards,
        'available_cards': available_cards,
        'total_categories': total_categories,
        'total_enquiries': total_enquiries,
        'new_enquiries': new_enquiries,
        'confirmed_orders': confirmed_orders,
        'pipeline_sum': pipeline_sum,
        'pending_contact': pending_contact,
        'recent_enquiries': recent_enquiries,
    }
