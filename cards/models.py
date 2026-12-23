import os
import random
import uuid
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from .validators import (
    validate_card_image,
    validate_external_image_url,
    card_image_upload_path,
    card_watermark_upload_path,
)
from .watermark import apply_watermark


# ========================================================
# 1. CATEGORY MODEL (Structured Taxonomy)
# ========================================================
class Category(models.Model):
    name = models.CharField(
        max_length=100,
        unique=True,
        help_text="Category name (e.g. Traditional, Royal Luxury, Floral, Designer)"
    )
    slug = models.SlugField(
        max_length=120,
        unique=True,
        blank=True,
        help_text="URL-friendly slug (auto-generated if left blank)"
    )
    description = models.TextField(
        blank=True,
        help_text="Short description of this wedding card collection"
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this category is displayed on the public website"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


# ========================================================
# 2. WEDDING CARD MODEL (Catalog & Artwork)
# ========================================================
class WeddingCard(models.Model):
    card_id = models.CharField(
        max_length=20,
        unique=True,
        help_text="Unique product identifier (e.g. 001, 002, RWC-101)"
    )
    name = models.CharField(
        max_length=200,
        help_text="Full title of the wedding invitation design"
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cards',
        help_text="Select collection category"
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Base price per card in INR (e.g. 35.00)"
    )
    description = models.TextField(
        help_text="Detailed description of card paper, size, foils, and printing details"
    )

    # External URL with security validation against SSRF
    image_url = models.URLField(
        max_length=500,
        blank=True,
        validators=[validate_external_image_url],
        help_text="Wedding card image ka URL paste karo (Safe HTTP/HTTPS only)."
    )

    # Master print-quality image (Safe upload with format, dimension & size validation)
    image = models.ImageField(
        upload_to=card_image_upload_path,
        blank=True,
        null=True,
        validators=[validate_card_image],
        help_text="Upload original print-quality card image (Max 8MB, JPG/PNG/WEBP)."
    )

    # Automatically generated watermarked preview for public website
    watermarked_image = models.ImageField(
        upload_to=card_watermark_upload_path,
        blank=True,
        null=True,
        editable=False,
        help_text="Auto-generated watermarked preview for the public catalogue."
    )

    is_available = models.BooleanField(
        default=True,
        help_text="Mark whether this card is currently available for enquiry"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['card_id']
        verbose_name = 'Wedding Card'
        verbose_name_plural = 'Wedding Cards'

    def __str__(self):
        return f"{self.card_id} - {self.name}"

    @property
    def category_name(self):
        """Helper property to safely display category name."""
        if self.category:
            return self.category.name
        return "General"

    @property
    def display_image_url(self):
        """
        Returns the watermarked public preview image URL if available,
        falling back gracefully to the original image URL or external URL.
        """
        if self.watermarked_image:
            try:
                return self.watermarked_image.url
            except ValueError:
                pass
        if self.image:
            try:
                return self.image.url
            except ValueError:
                pass
        if self.image_url:
            return self.image_url
        return None

    def generate_watermark(self, commit=False):
        """Generates or updates the watermarked preview from the master image."""
        if not self.image:
            return
        try:
            watermarked_file = apply_watermark(self.image)
            if self.watermarked_image:
                self.watermarked_image.delete(save=False)
            stem = os.path.splitext(os.path.basename(self.image.name))[0]
            ext = os.path.splitext(watermarked_file.name)[1] or '.jpg'
            self.watermarked_image.save(
                f"wm_{stem}{ext}",
                watermarked_file,
                save=commit
            )
        except Exception as exc:
            print(f"Warning: Watermark generation failed for card {self.card_id}: {exc}")

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'image' not in update_fields:
            super().save(*args, **kwargs)
            return

        is_new = self.pk is None
        orig_image = None
        if not is_new:
            try:
                orig_image = WeddingCard.objects.get(pk=self.pk).image
            except WeddingCard.DoesNotExist:
                orig_image = None

        # Clear stale watermark preview when master image is removed
        if not self.image and self.watermarked_image:
            self.watermarked_image.delete(save=False)
            self.watermarked_image = None

        super().save(*args, **kwargs)

        # Generate watermark when image is newly uploaded or replaced
        if self.image and (is_new or orig_image != self.image or not self.watermarked_image):
            self.generate_watermark(commit=True)


# ========================================================
# 3. FORMAL WEDDING CARD ENQUIRY (Cart to Business Lead)
# ========================================================
class WeddingCardEnquiry(models.Model):
    STATUS_CHOICES = [
        ('new', 'New Lead'),
        ('contacted', 'Customer Contacted'),
        ('sample_sent', 'Sample Sent'),
        ('quoted', 'Quotation Provided'),
        ('confirmed', 'Order Confirmed'),
        ('completed', 'Printing Completed'),
        ('cancelled', 'Cancelled'),
    ]

    enquiry_number = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
        help_text="Auto-generated unique enquiry tracking code (e.g. RWC-20261024-101)"
    )
    customer_name = models.CharField(
        max_length=100,
        help_text="Customer's full name"
    )
    customer_phone = models.CharField(
        max_length=20,
        help_text="Customer's primary contact / WhatsApp number"
    )
    customer_email = models.EmailField(
        max_length=254,
        blank=True,
        help_text="Customer's email address (optional)"
    )
    wedding_date = models.DateField(
        null=True,
        blank=True,
        help_text="Wedding or main function date"
    )
    event_city = models.CharField(
        max_length=100,
        blank=True,
        help_text="Delivery / Event City (e.g. Surat, Ahmedabad, Mumbai)"
    )
    customer_message = models.TextField(
        blank=True,
        help_text="Custom printing requirements or special notes from customer"
    )
    estimated_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.00,
        help_text="Estimated product total calculated at time of enquiry"
    )
    total_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Total number of invitation cards requested"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='new',
        help_text="Current pipeline stage for this enquiry"
    )
    admin_notes = models.TextField(
        blank=True,
        help_text="Internal staff notes (pricing discussions, call logs, customer requests)"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Wedding Card Enquiry'
        verbose_name_plural = 'Wedding Card Enquiries'

    def save(self, *args, **kwargs):
        if not self.enquiry_number:
            today_str = timezone.localdate().strftime('%Y%m%d')
            candidate = None
            for _ in range(25):
                rand_suffix = f"{random.randint(100, 999)}"
                attempt = f"RWC-{today_str}-{rand_suffix}"
                if not WeddingCardEnquiry.objects.filter(enquiry_number=attempt).exists():
                    candidate = attempt
                    break
            if candidate is None:
                candidate = f"RWC-{today_str}-{uuid.uuid4().hex[:6].upper()}"
            self.enquiry_number = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.enquiry_number} - {self.customer_name} ({self.get_status_display()})"


# ========================================================
# 4. ENQUIRY ITEM (Snapshot of Cards in an Enquiry)
# ========================================================
class EnquiryItem(models.Model):
    enquiry = models.ForeignKey(
        WeddingCardEnquiry,
        on_delete=models.CASCADE,
        related_name='items'
    )
    card = models.ForeignKey(
        WeddingCard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='enquiry_items',
        help_text="Reference to original card (null if card is deleted later)"
    )
    card_id_snapshot = models.CharField(
        max_length=20,
        help_text="Preserved card ID at enquiry time"
    )
    card_name = models.CharField(
        max_length=200,
        help_text="Preserved card title at enquiry time"
    )
    price_per_card = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Price at the time enquiry was submitted"
    )
    quantity = models.PositiveIntegerField(
        default=1,
        help_text="Quantity requested"
    )
    item_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Subtotal (price * quantity)"
    )

    class Meta:
        verbose_name = 'Enquiry Item'
        verbose_name_plural = 'Enquiry Items'

    def __str__(self):
        return f"{self.card_name} x {self.quantity} ({self.enquiry.enquiry_number})"


# ========================================================
# 5. GENERAL CONTACT ENQUIRY (Support & Queries)
# ========================================================
class ContactEnquiry(models.Model):
    SUBJECT_CHOICES = [
        ('Wedding Invitation Cards', 'Wedding Invitation Cards'),
        ('Custom Card Design', 'Custom Card Design'),
        ('Printing Enquiry', 'Printing Enquiry'),
        ('Bulk Order', 'Bulk Order'),
        ('Other', 'Other'),
    ]

    STATUS_CHOICES = [
        ('new', 'New'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
    ]

    name = models.CharField(max_length=100)
    email = models.EmailField(max_length=254)
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(
        max_length=100,
        choices=SUBJECT_CHOICES,
        blank=True
    )
    message = models.TextField(max_length=3000)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='new'
    )
    admin_notes = models.TextField(
        blank=True,
        help_text="Internal staff notes regarding this customer message"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Contact Enquiry'
        verbose_name_plural = 'Contact Enquiries'

    def __str__(self):
        return f"{self.name} - {self.created_at:%d-%m-%Y %H:%M}"
