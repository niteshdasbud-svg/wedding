import time
from decimal import Decimal
from django.core import mail
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User, Permission
from cards.models import (
    Category,
    WeddingCard,
    WeddingCardEnquiry,
    EnquiryItem,
    ContactEnquiry,
)


class RoyalWeddingCardsSecurityTests(TestCase):
    """
    Comprehensive Security & Functionality Verification Suite
    for Royal Wedding Cards website.
    """

    def setUp(self):
        # 1. Test Category
        self.category = Category.objects.create(
            name="Traditional Royal",
            slug="traditional-royal",
            description="Traditional wedding cards"
        )

        # 2. Test Wedding Card
        self.card = WeddingCard.objects.create(
            card_id="TEST-001",
            name="Classic Gold Ganesha Card",
            category=self.category,
            price=Decimal("45.00"),
            description="Fine handmade paper with gold foil embossing",
            is_available=True
        )

        # 3. Superuser
        self.superuser = User.objects.create_superuser(
            username='admin_boss',
            password='Password123#Secure',
            email='admin@royalcards.local'
        )

        # 4. Standard Staff (Limited permissions)
        self.staff_user = User.objects.create_user(
            username='staff_john',
            password='Password123#Staff',
            is_staff=True
        )

        # 5. Normal Public Customer (No staff status)
        self.customer_user = User.objects.create_user(
            username='customer_priya',
            password='Password123#Customer',
            is_staff=False
        )

        self.client = Client()

    # =========================================================================
    # 1. PUBLIC PAGES ACCESSIBILITY TESTS (Phase 1 & Phase 7)
    # =========================================================================
    def test_public_pages_accessible_without_auth(self):
        """All public customer pages must load without requiring customer login."""
        public_urls = [
            '/',
            '/our-cards/',
            f'/our-cards/{self.card.card_id}/',
            '/about/',
            '/contact/',
            '/cart/',
        ]
        for url in public_urls:
            response = self.client.get(url)
            self.assertEqual(
                response.status_code, 200,
                f"Public URL '{url}' should return 200 OK for visitors."
            )

    def test_catalogue_search_and_filter(self):
        """Search query and category filter should work smoothly."""
        res_search = self.client.get('/our-cards/', {'q': 'Ganesha'})
        self.assertEqual(res_search.status_code, 200)
        self.assertContains(res_search, "Classic Gold Ganesha Card")

        res_cat = self.client.get('/our-cards/', {'category': 'traditional-royal'})
        self.assertEqual(res_cat.status_code, 200)
        self.assertContains(res_cat, "Classic Gold Ganesha Card")

    # =========================================================================
    # 2. ENQUIRY CART OPERATIONS & SERVER-SIDE VALIDATION (Phase 3)
    # =========================================================================
    def test_enquiry_cart_flow(self):
        """Card can be added, updated, and removed from session enquiry cart."""
        # Add to cart
        res_add = self.client.post(f'/cart/add/{self.card.card_id}/', {'quantity': '100'})
        self.assertEqual(res_add.status_code, 302)
        cart = self.client.session.get('enquiry_cart', {})
        self.assertEqual(cart.get(self.card.card_id), 100)

        # Update cart quantity
        res_update = self.client.post(f'/cart/update/{self.card.card_id}/', {'quantity': '150'})
        self.assertEqual(res_update.status_code, 302)
        cart = self.client.session.get('enquiry_cart', {})
        self.assertEqual(cart.get(self.card.card_id), 150)

        # Remove from cart
        res_remove = self.client.post(f'/cart/remove/{self.card.card_id}/')
        self.assertEqual(res_remove.status_code, 302)
        cart = self.client.session.get('enquiry_cart', {})
        self.assertNotIn(self.card.card_id, cart)

    def test_enquiry_checkout_creates_records(self):
        """Valid cart checkout creates WeddingCardEnquiry and EnquiryItem records."""
        # Add card to cart
        self.client.post(f'/cart/add/{self.card.card_id}/', {'quantity': '200'})

        checkout_data = {
            'action': 'submit_enquiry',
            'customer_name': 'Aarav Sharma',
            'customer_phone': '9876543210',
            'customer_email': 'aarav@example.com',
            'event_city': 'Ahmedabad',
            'customer_message': 'Please include gold foil samples.',
            'website': '',  # Honeypot empty
        }
        res = self.client.post('/cart/', checkout_data)
        self.assertEqual(res.status_code, 302)

        enquiry = WeddingCardEnquiry.objects.filter(customer_name='Aarav Sharma').first()
        self.assertIsNotNone(enquiry)
        self.assertEqual(enquiry.total_quantity, 200)
        self.assertEqual(enquiry.estimated_total, Decimal("9000.00"))
        self.assertEqual(enquiry.items.count(), 1)

    def test_enquiry_checkout_honeypot_rejects_bots(self):
        """Bots that fill the honeypot field 'website' are safely rejected."""
        self.client.post(f'/cart/add/{self.card.card_id}/', {'quantity': '100'})
        bot_data = {
            'action': 'submit_enquiry',
            'customer_name': 'Spam Bot',
            'customer_phone': '9876543210',
            'website': 'http://spam-link.com',  # Bot trap
        }
        res = self.client.post('/cart/', bot_data)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(WeddingCardEnquiry.objects.filter(customer_name='Spam Bot').exists())

    def test_contact_form_saves_safely(self):
        """Valid contact form submission saves ContactEnquiry record."""
        contact_data = {
            'name': 'Bhavin Patel',
            'email': 'bhavin@example.com',
            'phone': '9123456789',
            'subject': 'Bulk Order',
            'message': 'We need 500 cards for December wedding.',
            'website': '',
        }
        res = self.client.post('/contact/', contact_data)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(ContactEnquiry.objects.filter(name='Bhavin Patel').exists())

    # =========================================================================
    # 3. IDOR DEFENSE & CUSTOMER PII PRIVACY TESTS (Phase 3)
    # =========================================================================
    def test_enquiry_success_idor_protection(self):
        """Strangers cannot view another customer's enquiry details by URL."""
        enquiry = WeddingCardEnquiry.objects.create(
            customer_name="Private Customer",
            customer_phone="9988776655",
            customer_email="private@example.com",
            total_quantity=300,
            estimated_total=Decimal("15000.00")
        )

        # Stranger client without session token
        stranger_client = Client()
        res_stranger = stranger_client.get(f'/cart/success/{enquiry.enquiry_number}/')
        self.assertEqual(
            res_stranger.status_code, 302,
            "Stranger must be redirected away from private customer enquiry."
        )
        self.assertEqual(res_stranger.get('Location'), '/our-cards/')

        # Owner client with session token
        owner_client = Client()
        s = owner_client.session
        s['last_enquiry_number'] = enquiry.enquiry_number
        s.save()
        res_owner = owner_client.get(f'/cart/success/{enquiry.enquiry_number}/')
        self.assertEqual(res_owner.status_code, 200)
        self.assertContains(res_owner, "Private Customer")

        # Staff client
        staff_client = Client()
        staff_client.force_login(self.staff_user)
        res_staff = staff_client.get(f'/cart/success/{enquiry.enquiry_number}/')
        self.assertEqual(res_staff.status_code, 200)

    # =========================================================================
    # 4. ADMIN PANEL SECURITY & ROUTING TESTS (Phase 2)
    # =========================================================================
    def test_admin_requires_authentication(self):
        """Unauthenticated visitor accessing /admin/ is redirected to storefront home ('/')."""
        # Built-in Django Admin redirects non-staff directly to client home
        res_admin = self.client.get('/admin/')
        self.assertEqual(res_admin.status_code, 302)
        self.assertEqual(res_admin.get('Location'), '/')

        # Custom Admin Portal redirects unauthenticated to /admin-login/
        res_panel = self.client.get('/admin-panel/')
        self.assertEqual(res_panel.status_code, 302)
        self.assertIn('/admin-login/', res_panel.get('Location'))

        # Staff login page is available at /admin-login/
        res_login = self.client.get('/admin-login/')
        self.assertEqual(res_login.status_code, 200)

    def test_non_staff_users_blocked_from_admin(self):
        """Ordinary authenticated customers are redirected directly to client home ('/')."""
        self.client.force_login(self.customer_user)

        res_admin = self.client.get('/admin/')
        self.assertEqual(res_admin.status_code, 302)
        self.assertEqual(res_admin.get('Location'), '/')

        res_panel = self.client.get('/admin-panel/')
        self.assertEqual(res_panel.status_code, 302)
        self.assertEqual(res_panel.get('Location'), '/')

        res_login = self.client.get('/admin-login/')
        self.assertEqual(res_login.status_code, 302)
        self.assertEqual(res_login.get('Location'), '/')

    def test_open_redirect_defense_on_login(self):
        """Protocol-relative and external open redirects on login are blocked."""
        res = self.client.get('/admin-login/?next=//evil-phishing.com')
        self.assertEqual(res.status_code, 200)
        # next field should be sanitized to empty string
        self.assertNotContains(res, 'value="//evil-phishing.com"')

    def test_protected_original_download_redirects_unauthenticated(self):
        """Accessing original artwork download redirects to admin login."""
        res = self.client.get(f'/cards/original/{self.card.card_id}/')
        self.assertEqual(res.status_code, 302)
        self.assertIn('/admin-login/', res.get('Location'))

    def test_protected_media_originals_route(self):
        """Direct media original requests redirect unauthenticated to admin login."""
        res = self.client.get('/media/wedding_cards/originals/secret.png')
        self.assertEqual(res.status_code, 302)
        self.assertIn('/admin-login/', res.get('Location'))

    def test_granular_permission_enforcement(self):
        """Staff without delete permission cannot delete cards."""
        self.client.force_login(self.staff_user)
        # staff_user does NOT have delete_weddingcard permission
        res = self.client.post(f'/admin-panel/cards/delete/{self.card.card_id}/')
        self.assertEqual(res.status_code, 302)
        # Card must still exist in database
        self.assertTrue(WeddingCard.objects.filter(card_id=self.card.card_id).exists())

    def test_superuser_has_full_admin_access(self):
        """Superuser has access to manage catalog and enquiries in admin panel."""
        self.client.force_login(self.superuser)
        res_dash = self.client.get('/admin-panel/')
        self.assertEqual(res_dash.status_code, 200)
        # /admin/ always redirects to home
        res_admin = self.client.get('/admin/')
        self.assertEqual(res_admin.status_code, 302)
        self.assertEqual(res_admin.get('Location'), '/')

    # =========================================================================
    # 5. ENQUIRY TRACKING, QUANTITY PRESETS & EMAIL NOTIFICATION TESTS
    # =========================================================================
    def test_track_enquiry_requires_matching_phone_and_hides_admin_notes(self):
        """Customers can track their own enquiry with ref + phone, without seeing internal admin notes."""
        enquiry = WeddingCardEnquiry.objects.create(
            customer_name="Meera Joshi",
            customer_phone="+91 98765 43210",
            total_quantity=250,
            estimated_total=Decimal("11250.00"),
            status="quoted",
            admin_notes="INTERNAL_SECRET_MARGIN_NOTE"
        )

        # GET page loads
        res_get = self.client.get('/track-enquiry/')
        self.assertEqual(res_get.status_code, 200)

        # Wrong phone fails
        res_bad = self.client.post('/track-enquiry/', {
            'enquiry_number': enquiry.enquiry_number,
            'customer_phone': '9000000000',
        })
        self.assertEqual(res_bad.status_code, 200)
        self.assertNotContains(res_bad, "Meera Joshi")

        # Matching phone succeeds and hides internal admin_notes
        res_ok = self.client.post('/track-enquiry/', {
            'enquiry_number': enquiry.enquiry_number,
            'customer_phone': '9876543210',
        })
        self.assertEqual(res_ok.status_code, 200)
        self.assertContains(res_ok, "Meera Joshi")
        self.assertContains(res_ok, "Quotation Provided")
        self.assertNotContains(res_ok, "INTERNAL_SECRET_MARGIN_NOTE")

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_email_notification_sent_on_enquiry_and_contact(self):
        """New checkout enquiry and contact submission send staff email alerts."""
        self.client.post(f'/cart/add/{self.card.card_id}/', {'quantity': '100'})
        self.client.post('/cart/', {
            'action': 'submit_enquiry',
            'customer_name': 'Kiran Desai',
            'customer_phone': '9812345678',
            'website': '',
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("New Quotation Enquiry", mail.outbox[0].subject)

        self.client.post('/contact/', {
            'name': 'Riya Shah',
            'email': 'riya@example.com',
            'message': 'Need sample kit details.',
            'website': '',
        })
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("New Contact Message", mail.outbox[1].subject)

    def test_card_detail_includes_quantity_presets(self):
        """Card detail page displays quick bulk quantity preset buttons."""
        res = self.client.get(f'/our-cards/{self.card.card_id}/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'data-qty="100"')
        self.assertContains(res, 'data-qty="500"')
