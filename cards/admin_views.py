import csv
import logging
import time
from functools import wraps
from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.db.models import Q, Sum, Count
from django.views.decorators.http import require_POST
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import HttpResponse, JsonResponse, Http404
from django.utils.http import url_has_allowed_host_and_scheme

from .models import (
    Category,
    WeddingCard,
    WeddingCardEnquiry,
    EnquiryItem,
    ContactEnquiry,
)
from .admin_forms import (
    AdminLoginForm,
    WeddingCardAdminForm,
    CategoryAdminForm,
    EnquiryStatusUpdateForm,
    ContactStatusUpdateForm,
)

logger = logging.getLogger('django.security')


# ==============================================================================
# STAFF AUTHORIZATION DECORATOR
# ==============================================================================
def staff_admin_required(view_func):
    """Restricts access to authenticated staff members; redirects to /admin-login/."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('admin_login')}?next={request.path}")
        if not request.user.is_staff:
            logger.warning(
                "Unauthorized staff portal access attempt by non-staff user: %s (IP: %s)",
                request.user.username,
                request.META.get('REMOTE_ADDR')
            )
            messages.error(request, "Access restricted to authorized staff accounts only.")
            return redirect('admin_login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


# ==============================================================================
# AUTHENTICATION VIEWS
# ==============================================================================
def admin_login_view(request):
    """
    Dedicated staff login page at /admin-login/.
    Protected against open redirects and brute-force attacks.
    """
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('custom_admin_dashboard')

    next_url = request.GET.get('next', '') or request.POST.get('next', '')
    # Validate next_url to protect against open redirects
    if next_url and not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        next_url = ''

    # Brute-force throttling: 5 failed attempts locks form for 60 seconds
    failed_attempts = request.session.get('admin_failed_logins', 0)
    last_failed_ts = request.session.get('admin_last_failed_ts', 0)
    current_time = time.time()

    if current_time - last_failed_ts > 60:
        failed_attempts = 0
        request.session['admin_failed_logins'] = 0

    if failed_attempts >= 5:
        lockout_remaining = max(1, int(60 - (current_time - last_failed_ts)))
        messages.error(
            request,
            f"Too many failed login attempts. Temporarily locked for security. Please wait {lockout_remaining} seconds."
        )
        return render(request, 'custom_admin/login.html', {
            'form': AdminLoginForm(),
            'next': next_url,
        })

    if request.method == 'POST':
        form = AdminLoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']

            user = authenticate(request, username=username, password=password)

            if user is not None:
                if user.is_staff and user.is_active:
                    login(request, user)
                    request.session['admin_failed_logins'] = 0
                    request.session.modified = True
                    logger.info(
                        "Successful admin login for user '%s' from IP %s",
                        username,
                        request.META.get('REMOTE_ADDR')
                    )
                    messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
                    if next_url and url_has_allowed_host_and_scheme(
                        url=next_url,
                        allowed_hosts={request.get_host()},
                        require_https=request.is_secure()
                    ):
                        return redirect(next_url)
                    return redirect('custom_admin_dashboard')
                else:
                    logger.warning(
                        "Admin login rejected for non-staff or inactive account: '%s' from IP %s",
                        username,
                        request.META.get('REMOTE_ADDR')
                    )
                    messages.error(request, "This account is not authorized as administrative staff.")
            else:
                new_attempts = failed_attempts + 1
                request.session['admin_failed_logins'] = new_attempts
                request.session['admin_last_failed_ts'] = current_time
                request.session.modified = True
                logger.warning(
                    "Failed admin login attempt (%d/5) for username: '%s' from IP %s",
                    new_attempts,
                    username,
                    request.META.get('REMOTE_ADDR')
                )
                if new_attempts >= 5:
                    messages.error(
                        request,
                        "Too many consecutive failed login attempts. Login temporarily locked for 60 seconds."
                    )
                else:
                    remaining = 5 - new_attempts
                    messages.error(
                        request,
                        f"Invalid admin username or password. ({remaining} attempts remaining before temporary lockout)."
                    )
    else:
        form = AdminLoginForm()

    return render(request, 'custom_admin/login.html', {
        'form': form,
        'next': next_url,
    })


def admin_logout_view(request):
    """Log out admin user and return to /admin-login/."""
    if request.user.is_authenticated:
        logger.info(
            "Admin logout for user '%s' from IP %s",
            request.user.username,
            request.META.get('REMOTE_ADDR')
        )
    logout(request)
    messages.info(request, "You have been logged out securely.")
    return redirect('admin_login')


# ==============================================================================
# CUSTOM ADMIN DASHBOARD
# ==============================================================================
@staff_admin_required
def admin_dashboard(request):
    """
    Overview dashboard with real database KPI metrics,
    recent orders, and quick business actions.
    """
    total_cards = WeddingCard.objects.count()
    available_cards = WeddingCard.objects.filter(is_available=True).count()
    out_of_stock = total_cards - available_cards
    total_categories = Category.objects.filter(is_active=True).count()

    total_enquiries = WeddingCardEnquiry.objects.count()
    new_leads = WeddingCardEnquiry.objects.filter(status='new').count()
    confirmed_orders = WeddingCardEnquiry.objects.filter(status__in=['confirmed', 'completed']).count()
    pipeline_sum = WeddingCardEnquiry.objects.aggregate(total=Sum('estimated_total'))['total'] or Decimal('0.00')

    pending_contacts = ContactEnquiry.objects.filter(status='new').count()

    # Recent enquiries
    recent_enquiries = WeddingCardEnquiry.objects.prefetch_related('items').order_by('-created_at')[:6]

    # Categories distribution
    categories_stat = Category.objects.annotate(card_count=Count('cards')).order_by('-card_count')[:4]

    return render(request, 'custom_admin/dashboard.html', {
        'total_cards': total_cards,
        'available_cards': available_cards,
        'out_of_stock': out_of_stock,
        'total_categories': total_categories,
        'total_enquiries': total_enquiries,
        'new_leads': new_leads,
        'confirmed_orders': confirmed_orders,
        'pipeline_sum': pipeline_sum,
        'pending_contacts': pending_contacts,
        'recent_enquiries': recent_enquiries,
        'categories_stat': categories_stat,
    })


# ==============================================================================
# WEDDING CARDS CRUD MANAGEMENT
# ==============================================================================
@staff_admin_required
def cards_list(request):
    """List, search, and filter wedding cards."""
    cards_qs = WeddingCard.objects.select_related('category').all()

    search_query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    stock_status = request.GET.get('stock', '').strip()

    if search_query:
        cards_qs = cards_qs.filter(
            Q(name__icontains=search_query)
            | Q(card_id__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(category__name__icontains=search_query)
        )

    if category_slug:
        cards_qs = cards_qs.filter(category__slug=category_slug)

    if stock_status == 'available':
        cards_qs = cards_qs.filter(is_available=True)
    elif stock_status == 'unavailable':
        cards_qs = cards_qs.filter(is_available=False)

    cards_qs = cards_qs.order_by('card_id')

    paginator = Paginator(cards_qs, 12)
    page_number = request.GET.get('page', 1)
    try:
        cards = paginator.page(page_number)
    except PageNotAnInteger:
        cards = paginator.page(1)
    except EmptyPage:
        cards = paginator.page(paginator.num_pages)

    categories = Category.objects.all().order_by('name')

    return render(request, 'custom_admin/cards_list.html', {
        'cards': cards,
        'categories': categories,
        'search_query': search_query,
        'selected_category': category_slug,
        'selected_stock': stock_status,
        'total_count': paginator.count,
    })


@staff_admin_required
def card_create(request):
    """Add a new wedding card to catalog (requires add_weddingcard permission)."""
    if not request.user.has_perm('cards.add_weddingcard'):
        messages.error(request, "Permission denied: You do not have permission to add wedding cards.")
        return redirect('custom_admin_cards')

    if request.method == 'POST':
        form = WeddingCardAdminForm(request.POST, request.FILES)
        if form.is_valid():
            card = form.save()
            messages.success(request, f"Wedding Card #{card.card_id} '{card.name}' created successfully with Laxmi Printing Press watermark.")
            return redirect('custom_admin_cards')
        else:
            messages.error(request, "Please correct the errors in the form below.")
    else:
        form = WeddingCardAdminForm()

    return render(request, 'custom_admin/card_form.html', {
        'form': form,
        'title': 'Add New Wedding Card',
        'is_edit': False,
    })


@staff_admin_required
def card_edit(request, card_id):
    """Edit existing wedding card (requires change_weddingcard permission)."""
    if not request.user.has_perm('cards.change_weddingcard'):
        messages.error(request, "Permission denied: You do not have permission to edit wedding cards.")
        return redirect('custom_admin_cards')

    card = get_object_or_404(WeddingCard, card_id=card_id)

    if request.method == 'POST':
        form = WeddingCardAdminForm(request.POST, request.FILES, instance=card)
        if form.is_valid():
            card = form.save()
            messages.success(request, f"Wedding Card #{card.card_id} updated successfully.")
            return redirect('custom_admin_cards')
        else:
            messages.error(request, "Please correct the errors in the form below.")
    else:
        form = WeddingCardAdminForm(instance=card)

    return render(request, 'custom_admin/card_form.html', {
        'form': form,
        'card': card,
        'title': f"Edit Card #{card.card_id} — {card.name}",
        'is_edit': True,
    })


@staff_admin_required
@require_POST
def card_delete(request, card_id):
    """Delete wedding card from catalog (requires delete_weddingcard permission)."""
    if not request.user.has_perm('cards.delete_weddingcard'):
        messages.error(request, "Permission denied: You do not have permission to delete wedding cards.")
        return redirect('custom_admin_cards')

    card = get_object_or_404(WeddingCard, card_id=card_id)
    card_name = card.name
    card.delete()
    messages.success(request, f"Wedding Card #{card_id} '{card_name}' deleted successfully.")
    return redirect('custom_admin_cards')


@staff_admin_required
@require_POST
def card_toggle_availability(request, card_id):
    """Quick toggle availability status (requires change_weddingcard permission)."""
    if not request.user.has_perm('cards.change_weddingcard'):
        messages.error(request, "Permission denied: You do not have permission to update wedding cards.")
        return redirect('custom_admin_cards')

    card = get_object_or_404(WeddingCard, card_id=card_id)
    card.is_available = not card.is_available
    card.save(update_fields=['is_available'])
    status_label = "Available" if card.is_available else "Out of Stock"
    messages.info(request, f"Card #{card.card_id} marked as {status_label}.")
    return redirect('custom_admin_cards')


@staff_admin_required
@require_POST
def card_regenerate_watermark(request, card_id):
    """Regenerate watermarked preview with Laxmi Printing Press stamp (requires change_weddingcard permission)."""
    if not request.user.has_perm('cards.change_weddingcard'):
        messages.error(request, "Permission denied: You do not have permission to update wedding cards.")
        return redirect('custom_admin_cards')

    card = get_object_or_404(WeddingCard, card_id=card_id)
    if card.image:
        card.generate_watermark(commit=True)
        messages.success(request, f"Watermarked preview regenerated for card #{card.card_id}.")
    else:
        messages.warning(request, f"Card #{card.card_id} does not have an original image uploaded.")
    return redirect('custom_admin_cards')


# ==============================================================================
# CATEGORIES MANAGEMENT
# ==============================================================================
@staff_admin_required
def categories_list(request):
    """List categories and provide quick creation form."""
    categories = Category.objects.annotate(card_count=Count('cards')).order_by('name')

    if request.method == 'POST':
        if not request.user.has_perm('cards.add_category'):
            messages.error(request, "Permission denied: You do not have permission to create categories.")
            return redirect('custom_admin_categories')

        form = CategoryAdminForm(request.POST)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f"Category '{cat.name}' created successfully.")
            return redirect('custom_admin_categories')
    else:
        form = CategoryAdminForm()

    return render(request, 'custom_admin/categories_list.html', {
        'categories': categories,
        'form': form,
    })


@staff_admin_required
def category_edit(request, category_id):
    """Edit category (requires change_category permission)."""
    if not request.user.has_perm('cards.change_category'):
        messages.error(request, "Permission denied: You do not have permission to edit categories.")
        return redirect('custom_admin_categories')

    category = get_object_or_404(Category, id=category_id)

    if request.method == 'POST':
        form = CategoryAdminForm(request.POST, instance=category)
        if form.is_valid():
            category = form.save()
            messages.success(request, f"Category '{category.name}' updated successfully.")
            return redirect('custom_admin_categories')
    else:
        form = CategoryAdminForm(instance=category)

    return render(request, 'custom_admin/category_edit.html', {
        'form': form,
        'category': category,
    })


@staff_admin_required
@require_POST
def category_delete(request, category_id):
    """Delete category (requires delete_category permission)."""
    if not request.user.has_perm('cards.delete_category'):
        messages.error(request, "Permission denied: You do not have permission to delete categories.")
        return redirect('custom_admin_categories')

    category = get_object_or_404(Category, id=category_id)
    cat_name = category.name
    category.delete()
    messages.success(request, f"Category '{cat_name}' deleted successfully.")
    return redirect('custom_admin_categories')


# ==============================================================================
# ENQUIRIES PIPELINE MANAGEMENT
# ==============================================================================
@staff_admin_required
def enquiries_list(request):
    """Customer quotation requests pipeline with status filtering."""
    enquiries_qs = WeddingCardEnquiry.objects.prefetch_related('items').all()

    status_filter = request.GET.get('status', '').strip()
    search_query = request.GET.get('q', '').strip()

    if status_filter:
        enquiries_qs = enquiries_qs.filter(status=status_filter)

    if search_query:
        enquiries_qs = enquiries_qs.filter(
            Q(enquiry_number__icontains=search_query)
            | Q(customer_name__icontains=search_query)
            | Q(customer_phone__icontains=search_query)
            | Q(customer_email__icontains=search_query)
            | Q(event_city__icontains=search_query)
        )

    enquiries_qs = enquiries_qs.order_by('-created_at')

    # Status counts for filter pills
    status_counts = dict(
        WeddingCardEnquiry.objects.values('status').annotate(count=Count('id')).values_list('status', 'count')
    )
    total_enquiries = WeddingCardEnquiry.objects.count()

    paginator = Paginator(enquiries_qs, 15)
    page_number = request.GET.get('page', 1)
    try:
        enquiries = paginator.page(page_number)
    except PageNotAnInteger:
        enquiries = paginator.page(1)
    except EmptyPage:
        enquiries = paginator.page(paginator.num_pages)

    return render(request, 'custom_admin/enquiries_list.html', {
        'enquiries': enquiries,
        'selected_status': status_filter,
        'search_query': search_query,
        'status_counts': status_counts,
        'total_enquiries': total_enquiries,
        'status_choices': WeddingCardEnquiry.STATUS_CHOICES,
    })


@staff_admin_required
def enquiry_detail(request, enquiry_number):
    """Detailed enquiry view, printable quotation dossier, and status updater."""
    enquiry = get_object_or_404(
        WeddingCardEnquiry.objects.prefetch_related('items__card'),
        enquiry_number=enquiry_number
    )

    if request.method == 'POST':
        if not request.user.has_perm('cards.change_weddingcardenquiry'):
            messages.error(request, "Permission denied: You do not have permission to update enquiries.")
            return redirect('custom_admin_enquiry_detail', enquiry_number=enquiry.enquiry_number)

        form = EnquiryStatusUpdateForm(request.POST, instance=enquiry)
        if form.is_valid():
            enquiry = form.save()
            messages.success(request, f"Enquiry #{enquiry.enquiry_number} status and notes updated.")
            return redirect('custom_admin_enquiry_detail', enquiry_number=enquiry.enquiry_number)
    else:
        form = EnquiryStatusUpdateForm(instance=enquiry)

    # Format customer WhatsApp outreach message
    customer_clean_phone = ''.join(filter(str.isdigit, enquiry.customer_phone))
    if customer_clean_phone.startswith('0'):
        customer_clean_phone = customer_clean_phone[1:]
    if len(customer_clean_phone) == 10:
        customer_clean_phone = '91' + customer_clean_phone

    outreach_text = (
        f"Namaste {enquiry.customer_name},\n\n"
        f"Thank you for contacting Laxmi Printing Press regarding your wedding card quotation "
        f"(Reference #{enquiry.enquiry_number}).\n\n"
        f"We have checked availability and custom printing options for your {enquiry.total_quantity} invitation cards. "
        f"Would you like us to share physical sample kits or digital calligraphy proof designs?"
    )
    import urllib.parse
    whatsapp_outreach_url = f"https://wa.me/{customer_clean_phone}?text={urllib.parse.quote(outreach_text)}"

    return render(request, 'custom_admin/enquiry_detail.html', {
        'enquiry': enquiry,
        'form': form,
        'whatsapp_outreach_url': whatsapp_outreach_url,
    })


@staff_admin_required
def enquiries_export_csv(request):
    """Export filtered or all enquiries to CSV (requires view_weddingcardenquiry permission)."""
    if not request.user.has_perm('cards.view_weddingcardenquiry'):
        messages.error(request, "Permission denied: You do not have permission to export customer enquiry records.")
        return redirect('custom_admin_enquiries')

    enquiries_qs = WeddingCardEnquiry.objects.prefetch_related('items').all().order_by('-created_at')

    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        enquiries_qs = enquiries_qs.filter(status=status_filter)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="wedding_enquiries_export.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'Enquiry #',
        'Customer Name',
        'Phone',
        'Email',
        'Wedding Date',
        'City',
        'Total Quantity',
        'Estimated Total (INR)',
        'Status',
        'Created Date',
        'Cards Ordered',
        'Customer Note',
        'Staff Internal Notes',
    ])

    for enq in enquiries_qs:
        items_summary = "; ".join([
            f"{it.card_name} x {it.quantity}" for it in enq.items.all()
        ])
        writer.writerow([
            enq.enquiry_number,
            enq.customer_name,
            enq.customer_phone,
            enq.customer_email,
            enq.wedding_date.strftime('%Y-%m-%d') if enq.wedding_date else '',
            enq.event_city,
            enq.total_quantity,
            f"{enq.estimated_total:.2f}",
            enq.get_status_display(),
            enq.created_at.strftime('%Y-%m-%d %H:%M'),
            items_summary,
            enq.customer_message,
            enq.admin_notes,
        ])

    return response


# ==============================================================================
# CONTACT INQUIRIES MANAGEMENT
# ==============================================================================
@staff_admin_required
def contacts_list(request):
    """List all contact form messages."""
    contacts_qs = ContactEnquiry.objects.all().order_by('-created_at')

    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        contacts_qs = contacts_qs.filter(status=status_filter)

    paginator = Paginator(contacts_qs, 15)
    page_number = request.GET.get('page', 1)
    try:
        contacts = paginator.page(page_number)
    except PageNotAnInteger:
        contacts = paginator.page(1)
    except EmptyPage:
        contacts = paginator.page(paginator.num_pages)

    return render(request, 'custom_admin/contacts_list.html', {
        'contacts': contacts,
        'selected_status': status_filter,
    })


@staff_admin_required
def contact_detail(request, contact_id):
    """View customer message and update status."""
    contact = get_object_or_404(ContactEnquiry, id=contact_id)

    if request.method == 'POST':
        if not request.user.has_perm('cards.change_contactenquiry'):
            messages.error(request, "Permission denied: You do not have permission to update contact messages.")
            return redirect('custom_admin_contacts')

        form = ContactStatusUpdateForm(request.POST, instance=contact)
        if form.is_valid():
            contact = form.save()
            messages.success(request, f"Message from {contact.name} updated.")
            return redirect('custom_admin_contacts')
    else:
        form = ContactStatusUpdateForm(instance=contact)

    return render(request, 'custom_admin/contact_detail.html', {
        'contact': contact,
        'form': form,
    })


@staff_admin_required
@require_POST
def contact_delete(request, contact_id):
    """Delete contact message (requires delete_contactenquiry permission)."""
    if not request.user.has_perm('cards.delete_contactenquiry'):
        messages.error(request, "Permission denied: You do not have permission to delete contact messages.")
        return redirect('custom_admin_contacts')

    contact = get_object_or_404(ContactEnquiry, id=contact_id)
    contact.delete()
    messages.success(request, "Contact message deleted.")
    return redirect('custom_admin_contacts')
