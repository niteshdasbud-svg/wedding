import os
import re
import time
import urllib.parse
from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import Http404, FileResponse, HttpResponseForbidden
from django.conf import settings

from .models import (
    Category,
    WeddingCard,
    WeddingCardEnquiry,
    EnquiryItem,
    ContactEnquiry,
)
from .forms import EnquiryCheckoutForm, ContactForm, EnquiryTrackForm
from .notifications import notify_new_enquiry, notify_new_contact


# ==============================================================================
# USER PANEL: HOME VIEW
# ==============================================================================
def home(request):
    """
    Storefront homepage.
    Displays recent featured wedding cards and categorised collections.
    """
    featured_cards = WeddingCard.objects.filter(
        is_available=True
    ).select_related('category').order_by('-created_at')[:4]

    hero_cards = [
        card for card in WeddingCard.objects.filter(is_available=True).order_by('card_id')
        if card.display_image_url
    ][:3]

    categories = Category.objects.filter(is_active=True).order_by('name')

    category_sections = []
    for cat in categories:
        cat_cards = cat.cards.filter(is_available=True).order_by('name')[:4]
        if cat_cards.exists():
            category_sections.append({
                'category': cat,
                'name': cat.name,
                'slug': cat.slug,
                'cards': cat_cards,
            })

    return render(request, 'home.html', {
        'featured_cards': featured_cards,
        'hero_cards': hero_cards,
        'category_sections': category_sections,
    })


# ==============================================================================
# USER PANEL: CATALOGUE VIEW
# ==============================================================================
def our_cards(request):
    """
    Wedding card catalogue with search, category filtering,
    price sorting, and pagination.
    """
    cards_qs = WeddingCard.objects.select_related('category').all()

    search_query = request.GET.get('q', '').strip()
    selected_category_slug = request.GET.get('category', '').strip()
    sort_by = request.GET.get('sort', '').strip()

    # Search filter
    if search_query:
        cards_qs = cards_qs.filter(
            Q(name__icontains=search_query)
            | Q(card_id__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(category__name__icontains=search_query)
        )

    # Category filter (by slug or name)
    active_category = None
    if selected_category_slug:
        active_category = Category.objects.filter(
            Q(slug=selected_category_slug) | Q(name=selected_category_slug)
        ).first()
        if active_category:
            cards_qs = cards_qs.filter(category=active_category)

    # Sorting
    if sort_by == 'price_low':
        cards_qs = cards_qs.order_by('price', 'name')
    elif sort_by == 'price_high':
        cards_qs = cards_qs.order_by('-price', 'name')
    elif sort_by == 'newest':
        cards_qs = cards_qs.order_by('-created_at')
    else:
        cards_qs = cards_qs.order_by('name')

    # All active categories for filter bar
    categories = Category.objects.filter(is_active=True).order_by('name')

    # Pagination: 9 cards per page (balanced 3x3 layout)
    paginator = Paginator(cards_qs, 9)
    page_number = request.GET.get('page', 1)
    try:
        cards = paginator.page(page_number)
    except PageNotAnInteger:
        cards = paginator.page(1)
    except EmptyPage:
        cards = paginator.page(paginator.num_pages)

    return render(request, 'our_cards.html', {
        'cards': cards,
        'categories': categories,
        'search_query': search_query,
        'selected_category': selected_category_slug,
        'active_category': active_category,
        'sort_by': sort_by,
        'total_results': paginator.count,
    })


# ==============================================================================
# USER PANEL: CARD DETAIL VIEW
# ==============================================================================
def card_detail(request, card_id):
    """Individual card detail page with related designs."""
    card = get_object_or_404(
        WeddingCard.objects.select_related('category'),
        card_id=card_id
    )

    # Related designs from the same category
    related_cards = []
    if card.category:
        related_cards = WeddingCard.objects.filter(
            category=card.category,
            is_available=True
        ).exclude(card_id=card.card_id)[:3]

    return render(request, 'card_detail.html', {
        'card': card,
        'related_cards': related_cards,
    })


# ==============================================================================
# SECURE STAFF-ONLY MASTER ARTWORK DOWNLOAD
# ==============================================================================
@staff_member_required(login_url='admin_login')
def download_original_card_image(request, card_id):
    """
    Staff-only authorization:
    Only authenticated staff members can download the raw, print-quality
    master image file. Public visitors are blocked.
    """
    if not request.user.is_staff:
        return HttpResponseForbidden(
            "Access denied: Only authorized staff members can access print-quality original images."
        )

    card = get_object_or_404(WeddingCard, card_id=card_id)

    if not card.image:
        raise Http404("No original image uploaded for this wedding card.")

    try:
        image_path = card.image.path
        if not os.path.exists(image_path):
            raise Http404("Original image file not found on disk.")

        filename = f"{card.card_id}_{os.path.basename(image_path)}"
        return FileResponse(
            open(image_path, 'rb'),
            as_attachment=True,
            filename=filename
        )
    except Exception as exc:
        raise Http404("Unable to read image file.") from exc


# ==============================================================================
# ENQUIRY CART OPERATIONS
# ==============================================================================
@require_POST
def add_to_cart(request, card_id):
    """Add card to session enquiry cart with quantity validation."""
    card = get_object_or_404(
        WeddingCard,
        card_id=card_id,
        is_available=True
    )

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    quantity = max(1, min(quantity, 100000))

    cart = request.session.get('enquiry_cart', {})
    cart_key = str(card.card_id)

    try:
        current_quantity = int(cart.get(cart_key, 0))
    except (TypeError, ValueError):
        current_quantity = 0

    cart[cart_key] = min(
        max(current_quantity, 0) + quantity,
        100000
    )

    request.session['enquiry_cart'] = cart
    request.session.modified = True

    messages.success(request, f"'{card.name}' added to your enquiry cart.")
    return redirect('enquiry_cart')


@require_POST
def update_cart(request, card_id):
    """Update item quantity in session enquiry cart."""
    cart = request.session.get('enquiry_cart', {})
    cart_key = str(card_id)

    if cart_key not in cart:
        return redirect('enquiry_cart')

    card = WeddingCard.objects.filter(
        card_id=card_id,
        is_available=True
    ).first()

    if card is None:
        cart.pop(cart_key, None)
        request.session['enquiry_cart'] = cart
        request.session.modified = True
        return redirect('enquiry_cart')

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        cart.pop(cart_key, None)
        messages.info(request, f"Removed '{card.name}' from your enquiry cart.")
    else:
        cart[cart_key] = min(quantity, 100000)
        messages.success(request, f"Updated quantity for '{card.name}'.")

    request.session['enquiry_cart'] = cart
    request.session.modified = True

    return redirect('enquiry_cart')


@require_POST
def remove_from_cart(request, card_id):
    """Remove item from session enquiry cart."""
    cart = request.session.get('enquiry_cart', {})
    cart.pop(str(card_id), None)

    request.session['enquiry_cart'] = cart
    request.session.modified = True

    messages.info(request, "Item removed from your enquiry cart.")
    return redirect('enquiry_cart')


def enquiry_cart(request):
    """
    Enquiry cart view and checkout processing.
    - GET: Shows items in cart, live totals, and customer details form.
    - POST: Validates customer form, enforces rate-limiting against spam bots,
      creates official WeddingCardEnquiry in database, snapshots EnquiryItems,
      registers reference in session for private access, clears cart, and redirects.
    """
    session_cart = request.session.get('enquiry_cart', {})
    cart_items = []
    total_quantity = 0
    grand_total = Decimal('0.00')

    # Resolve items against current database state (security: prevents client price tampering)
    for card_id, quantity in session_cart.items():
        card = WeddingCard.objects.filter(
            card_id=card_id,
            is_available=True
        ).first()

        if card is None:
            continue

        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            quantity = 1

        quantity = max(1, min(quantity, 100000))
        item_total = card.price * quantity

        cart_items.append({
            'card': card,
            'quantity': quantity,
            'item_total': item_total,
        })

        total_quantity += quantity
        grand_total += item_total

    # Handle Enquiry Submission (Checkout)
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'submit_enquiry':
            if not cart_items:
                messages.error(request, "Your cart is empty. Please add wedding cards before submitting an enquiry.")
                return redirect('our_cards')

            # Anti-spam rate limiting: 20-second cooldown between checkout submissions
            last_enquiry_ts = request.session.get('last_enquiry_ts', 0)
            current_time = time.time()
            if current_time - last_enquiry_ts < 20:
                messages.warning(
                    request,
                    "You recently submitted an enquiry. Please wait a few moments before sending another."
                )
                return redirect('enquiry_cart')

            form = EnquiryCheckoutForm(request.POST)
            if form.is_valid():
                # Anti-spam Honeypot check passed
                customer_name = form.cleaned_data['customer_name']
                customer_phone = form.cleaned_data['customer_phone']
                customer_email = form.cleaned_data.get('customer_email', '')
                wedding_date = form.cleaned_data.get('wedding_date')
                event_city = form.cleaned_data.get('event_city', '')
                customer_message = form.cleaned_data.get('customer_message', '')

                # 1. Create WeddingCardEnquiry safely via ORM
                enquiry = WeddingCardEnquiry.objects.create(
                    customer_name=customer_name,
                    customer_phone=customer_phone,
                    customer_email=customer_email,
                    wedding_date=wedding_date,
                    event_city=event_city,
                    customer_message=customer_message,
                    total_quantity=total_quantity,
                    estimated_total=grand_total,
                    status='new',
                )

                # 2. Create snapshot EnquiryItems
                for item in cart_items:
                    EnquiryItem.objects.create(
                        enquiry=enquiry,
                        card=item['card'],
                        card_id_snapshot=item['card'].card_id,
                        card_name=item['card'].name,
                        price_per_card=item['card'].price,
                        quantity=item['quantity'],
                        item_total=item['item_total'],
                    )

                # 3. Clear session cart, save submission ownership token, and update timestamp
                request.session['enquiry_cart'] = {}
                request.session['last_enquiry_number'] = enquiry.enquiry_number
                submitted_enquiries = request.session.get('submitted_enquiries', [])
                if enquiry.enquiry_number not in submitted_enquiries:
                    submitted_enquiries.append(enquiry.enquiry_number)
                request.session['submitted_enquiries'] = submitted_enquiries
                request.session['last_enquiry_ts'] = current_time
                request.session.modified = True

                notify_new_enquiry(enquiry)

                messages.success(
                    request,
                    f"Thank you, {customer_name}! Your wedding card quotation request #{enquiry.enquiry_number} has been received."
                )

                return redirect('enquiry_success', enquiry_number=enquiry.enquiry_number)
            else:
                messages.error(request, "Please check the details you entered below.")
        else:
            form = EnquiryCheckoutForm()
    else:
        form = EnquiryCheckoutForm()

    return render(request, 'cart.html', {
        'cart_items': cart_items,
        'total_quantity': total_quantity,
        'grand_total': grand_total,
        'form': form,
    })


# ==============================================================================
# ENQUIRY CONFIRMATION VIEW (PRIVACY & IDOR PROTECTED)
# ==============================================================================
def enquiry_success(request, enquiry_number):
    """
    Displays the confirmed enquiry reference, summary breakdown,
    and a pre-filled direct WhatsApp link to Laxmi Printing Press.
    Privacy Protection: Only the session owner who submitted the enquiry
    or an authenticated staff member is permitted to view these details.
    """
    enquiry = get_object_or_404(
        WeddingCardEnquiry.objects.prefetch_related('items'),
        enquiry_number=enquiry_number
    )

    # Privacy & IDOR verification
    submitted = request.session.get('submitted_enquiries', [])
    last_enq = request.session.get('last_enquiry_number', '')
    is_owner = (enquiry_number == last_enq) or (enquiry_number in submitted)
    is_staff = request.user.is_authenticated and request.user.is_staff

    if not (is_owner or is_staff):
        messages.error(request, "Access restricted: You do not have permission to view this customer enquiry.")
        return redirect('our_cards')

    # Format WhatsApp enquiry message
    whatsapp_number = getattr(settings, 'WHATSAPP_BUSINESS_NUMBER', '919876543210')
    message_lines = [
        "👑 *Laxmi Printing Press — Wedding Cards*",
        f"📋 *Enquiry Reference:* {enquiry.enquiry_number}",
        f"👤 *Customer:* {enquiry.customer_name}",
        f"📞 *Phone:* {enquiry.customer_phone}",
    ]

    if enquiry.wedding_date:
        message_lines.append(f"📅 *Wedding Date:* {enquiry.wedding_date.strftime('%d-%b-%Y')}")
    if enquiry.event_city:
        message_lines.append(f"📍 *City:* {enquiry.event_city}")

    message_lines.append("\n*Selected Wedding Cards:*")
    for idx, item in enumerate(enquiry.items.all(), 1):
        message_lines.append(
            f"{idx}. {item.card_name} (ID: {item.card_id_snapshot}) — {item.quantity} pcs @ ₹{item.price_per_card} = ₹{item.item_total}"
        )

    message_lines.append(f"\n*Total Cards:* {enquiry.total_quantity} pcs")
    message_lines.append(f"*Estimated Total:* ₹{enquiry.estimated_total:,.2f}")

    if enquiry.customer_message:
        message_lines.append(f"\n💬 *Note:* {enquiry.customer_message}")

    message_lines.append("\nHello Laxmi Printing Press, I submitted this quotation request on your website and would like to discuss sample delivery and printing details.")

    full_message = "\n".join(message_lines)
    whatsapp_url = f"https://wa.me/{whatsapp_number}?text={urllib.parse.quote(full_message)}"

    return render(request, 'enquiry_success.html', {
        'enquiry': enquiry,
        'whatsapp_url': whatsapp_url,
        'business_phone': getattr(settings, 'BUSINESS_PHONE', '+91 98765 43210'),
    })


# ==============================================================================
# ABOUT VIEW
# ==============================================================================
def about(request):
    """Our story and craftsmanship page."""
    return render(request, 'about.html')


# ==============================================================================
# CONTACT VIEW (WITH SPAM PROTECTION & RATE LIMITING)
# ==============================================================================
def contact(request):
    """
    Contact us page with server-side validation, bot honeypot,
    and 30-second session rate-limiting.
    """
    if request.method == 'POST':
        # Rate-limiting check: Prevent repeated spam submits within 30 seconds
        last_submit_time = request.session.get('last_contact_ts', 0)
        current_time = time.time()
        if current_time - last_submit_time < 30:
            messages.warning(
                request,
                "You recently submitted a message. Please wait a few moments before sending another."
            )
            return redirect('contact')

        form = ContactForm(request.POST)
        if form.is_valid():
            # Save enquiry safely via ORM
            contact_obj = ContactEnquiry.objects.create(
                name=form.cleaned_data['name'],
                email=form.cleaned_data['email'],
                phone=form.cleaned_data.get('phone', ''),
                subject=form.cleaned_data.get('subject', ''),
                message=form.cleaned_data['message'],
                status='new',
            )
            notify_new_contact(contact_obj)

            # Record submission timestamp
            request.session['last_contact_ts'] = current_time
            request.session.modified = True

            messages.success(
                request,
                "Thank you! Your enquiry has been submitted successfully. Our team will contact you shortly."
            )
            return redirect('contact')
        else:
            errors = []
            for field, field_errors in form.errors.items():
                for err in field_errors:
                    errors.append(f"{field.capitalize()}: {err}" if field != '__all__' else err)

            return render(request, 'contact.html', {
                'form_errors': errors,
                'form_data': request.POST,
            })

    return render(request, 'contact.html', {
        'form_data': {
            'name': '',
            'email': '',
            'phone': '',
            'subject': '',
            'message': '',
        }
    })


# ==============================================================================
# TRACK ENQUIRY STATUS VIEW (VERIFIED BY REF + REGISTERED PHONE)
# ==============================================================================
def track_enquiry(request):
    """
    Allows customers to check live status of their quotation enquiry
    using both their Enquiry Reference Number and registered phone number.
    """
    enquiry = None
    not_found = False

    if request.method == 'POST':
        now = time.time()
        last_try_ts = request.session.get('track_last_ts', 0)
        attempts = request.session.get('track_attempts', 0)
        if now - last_try_ts > 60:
            attempts = 0
        if attempts >= 10:
            messages.error(request, "Too many lookup attempts. Please wait a minute and try again.")
            form = EnquiryTrackForm(request.POST)
            return render(request, 'track_enquiry.html', {
                'form': form,
                'enquiry': None,
                'not_found': False,
            })

        form = EnquiryTrackForm(request.POST)
        if form.is_valid():
            ref = form.cleaned_data['enquiry_number']
            phone_last10 = form.cleaned_data['customer_phone']

            candidate = WeddingCardEnquiry.objects.prefetch_related('items').filter(
                enquiry_number__iexact=ref
            ).first()

            if candidate:
                stored_digits = re.sub(r'\D', '', candidate.customer_phone)[-10:]
                if stored_digits and stored_digits == phone_last10:
                    enquiry = candidate
                    request.session['track_attempts'] = 0
                else:
                    not_found = True
            else:
                not_found = True

            if not_found:
                request.session['track_attempts'] = attempts + 1
                request.session['track_last_ts'] = now
                request.session.modified = True
    else:
        initial = {}
        ref_param = request.GET.get('ref', '').strip()
        if ref_param:
            initial['enquiry_number'] = ref_param
        form = EnquiryTrackForm(initial=initial)

    status_steps = [
        ('new', 'Enquiry Received'),
        ('contacted', 'Team Contacted'),
        ('sample_sent', 'Sample Dispatched'),
        ('quoted', 'Quotation Shared'),
        ('confirmed', 'Order Confirmed'),
        ('completed', 'Printing Completed'),
    ]
    active_step_index = -1
    if enquiry:
        for idx, (code, _) in enumerate(status_steps):
            if enquiry.status == code:
                active_step_index = idx
                break

    return render(request, 'track_enquiry.html', {
        'form': form,
        'enquiry': enquiry,
        'not_found': not_found,
        'status_steps': status_steps,
        'active_step_index': active_step_index,
    })
