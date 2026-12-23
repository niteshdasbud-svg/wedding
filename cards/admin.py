import csv
from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html
from django.urls import reverse

from .models import (
    Category,
    WeddingCard,
    WeddingCardEnquiry,
    EnquiryItem,
    ContactEnquiry,
)

# ==============================================================================
# ADMIN SITE CUSTOMIZATION
# ==============================================================================
admin.site.site_header = "Laxmi Printing Press — Wedding Cards Admin"
admin.site.site_title = "Laxmi Printing Press Portal"
admin.site.index_title = "Store Management & Customer Enquiry Pipeline"


# ==============================================================================
# CATEGORY ADMIN
# ==============================================================================
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'slug',
        'card_count_badge',
        'is_active',
        'created_at',
    )
    list_filter = ('is_active',)
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}
    list_editable = ('is_active',)

    @admin.display(description="Total Cards")
    def card_count_badge(self, obj):
        count = obj.cards.count()
        return format_html(
            '<span style="padding: 3px 8px; border-radius: 12px; '
            'background: #eef2f7; color: #204060; font-weight: 600;">{} cards</span>',
            count
        )


# ==============================================================================
# WEDDING CARD ADMIN
# ==============================================================================
@admin.register(WeddingCard)
class WeddingCardAdmin(admin.ModelAdmin):
    list_display = (
        'thumbnail_preview',
        'card_id',
        'name',
        'category',
        'price',
        'is_available',
        'watermark_status',
        'master_download_link',
    )
    list_display_links = ('thumbnail_preview', 'card_id', 'name')
    list_filter = ('category', 'is_available')
    search_fields = ('card_id', 'name', 'description')
    list_editable = ('price', 'is_available')
    readonly_fields = (
        'card_preview_large',
        'watermarked_preview_large',
        'created_at',
    )

    fieldsets = (
        ("Essential Details", {
            'fields': (
                'card_id',
                'name',
                'category',
                'price',
                'is_available',
            )
        }),
        ("Card Specification & Description", {
            'fields': ('description',)
        }),
        ("Original Artwork & Protected Preview", {
            'fields': (
                'image',
                'card_preview_large',
                'watermarked_image',
                'watermarked_preview_large',
                'image_url',
            ),
            'description': (
                "Upload high-resolution master artwork. A watermarked, optimized copy "
                "branded with 'Laxmi Printing Press' is generated automatically on save."
            )
        }),
        ("Audit Metadata", {
            'fields': ('created_at',),
            'classes': ('collapse',),
        }),
    )

    actions = [
        'mark_as_available',
        'mark_as_unavailable',
        'regenerate_watermarks',
    ]

    @admin.display(description="Preview")
    def thumbnail_preview(self, obj):
        url = obj.display_image_url
        if url:
            return format_html(
                '<img src="{}" style="width: 55px; height: 38px; '
                'object-fit: cover; border-radius: 4px; border: 1px solid #ddd;" />',
                url
            )
        return format_html('<span style="color: #999;">No Image</span>')

    @admin.display(description="Original Artwork Preview")
    def card_preview_large(self, obj):
        if obj.image:
            return format_html(
                '<div style="margin: 6px 0;">'
                '<img src="{}" style="max-width: 320px; max-height: 220px; '
                'object-fit: contain; border: 1px solid #ccc; border-radius: 6px;" /><br>'
                '<small style="color: #666;">Raw print-ready original master</small></div>',
                obj.image.url
            )
        return "No original uploaded."

    @admin.display(description="Public Watermarked Preview")
    def watermarked_preview_large(self, obj):
        if obj.watermarked_image:
            return format_html(
                '<div style="margin: 6px 0;">'
                '<img src="{}" style="max-width: 320px; max-height: 220px; '
                'object-fit: contain; border: 1px solid #ccc; border-radius: 6px;" /><br>'
                '<small style="color: #2e6930; font-weight: 600;">'
                'Protected preview (Branded Laxmi Printing Press)</small></div>',
                obj.watermarked_image.url
            )
        return "Not generated yet."

    @admin.display(description="Watermark")
    def watermark_status(self, obj):
        if obj.watermarked_image:
            return format_html(
                '<span style="color: #155724; background: #d4edda; '
                'padding: 3px 8px; border-radius: 10px; font-size: 11px; font-weight: 600;">'
                'Protected</span>'
            )
        return format_html(
            '<span style="color: #856404; background: #fff3cd; '
            'padding: 3px 8px; border-radius: 10px; font-size: 11px;">'
            'Pending</span>'
        )

    @admin.display(description="Master File")
    def master_download_link(self, obj):
        if obj.image:
            url = reverse('download_original_image', args=[obj.card_id])
            return format_html(
                '<a href="{}" style="padding: 4px 8px; background: #553311; '
                'color: #fff; border-radius: 4px; text-decoration: none; font-size: 11px; font-weight: 600;">'
                'Download Master</a>',
                url
            )
        return "-"

    @admin.action(description="Mark selected cards as Available")
    def mark_as_available(self, request, queryset):
        updated = queryset.update(is_available=True)
        self.message_user(request, f"{updated} card(s) marked as Available.")

    @admin.action(description="Mark selected cards as Out of Stock / Unavailable")
    def mark_as_unavailable(self, request, queryset):
        updated = queryset.update(is_available=False)
        self.message_user(request, f"{updated} card(s) marked as Unavailable.")

    @admin.action(description="Regenerate watermarks for selected cards")
    def regenerate_watermarks(self, request, queryset):
        count = 0
        for card in queryset:
            if card.image:
                try:
                    card.generate_watermark(commit=True)
                    count += 1
                except Exception as exc:
                    self.message_user(
                        request,
                        f"Error watermarking card {card.card_id}: {exc}",
                        level='error'
                    )
        self.message_user(request, f"Successfully regenerated watermarks for {count} card(s).")


# ==============================================================================
# ENQUIRY ITEM INLINE
# ==============================================================================
class EnquiryItemInline(admin.TabularInline):
    model = EnquiryItem
    extra = 0
    can_delete = False
    readonly_fields = (
        'card_id_snapshot',
        'card_name',
        'price_per_card',
        'quantity',
        'item_total',
        'view_card_link',
    )
    fields = (
        'card_id_snapshot',
        'card_name',
        'price_per_card',
        'quantity',
        'item_total',
        'view_card_link',
    )

    @admin.display(description="Catalog Link")
    def view_card_link(self, obj):
        if obj.card:
            url = reverse('admin:cards_weddingcard_change', args=[obj.card.id])
            return format_html(
                '<a href="{}" target="_blank" style="color: #69472f; font-weight: 600;">'
                'View in Catalog &rarr;</a>',
                url
            )
        return format_html('<span style="color: #888;">(Card archived)</span>')


# ==============================================================================
# WEDDING CARD ENQUIRY ADMIN
# ==============================================================================
@admin.register(WeddingCardEnquiry)
class WeddingCardEnquiryAdmin(admin.ModelAdmin):
    list_display = (
        'enquiry_number',
        'customer_name',
        'customer_phone',
        'wedding_date',
        'total_quantity',
        'estimated_total_display',
        'status_badge',
        'created_at',
    )
    list_display_links = ('enquiry_number', 'customer_name')
    list_filter = ('status', 'created_at', 'wedding_date')
    search_fields = (
        'enquiry_number',
        'customer_name',
        'customer_phone',
        'customer_email',
        'event_city',
    )
    readonly_fields = (
        'enquiry_number',
        'customer_name',
        'customer_phone',
        'customer_email',
        'wedding_date',
        'event_city',
        'customer_message',
        'total_quantity',
        'estimated_total',
        'created_at',
        'updated_at',
    )
    inlines = [EnquiryItemInline]

    fieldsets = (
        ("Enquiry Header & Pipeline Status", {
            'fields': (
                'enquiry_number',
                'status',
                'created_at',
                'updated_at',
            )
        }),
        ("Customer Details", {
            'fields': (
                'customer_name',
                'customer_phone',
                'customer_email',
                'wedding_date',
                'event_city',
            )
        }),
        ("Customer Requirements & Totals", {
            'fields': (
                'customer_message',
                'total_quantity',
                'estimated_total',
            )
        }),
        ("Internal Staff Notes & Progress Log", {
            'fields': ('admin_notes',),
            'description': "Log customer call notes, quote details, paper choices, and sample dispatch dates."
        }),
    )

    actions = [
        'export_enquiries_csv',
        'mark_as_contacted',
        'mark_as_sample_sent',
        'mark_as_quoted',
        'mark_as_confirmed',
        'mark_as_completed',
    ]

    @admin.display(description="Estimated Total")
    def estimated_total_display(self, obj):
        val = f"₹{obj.estimated_total:,.2f}"
        return format_html('<strong>{}</strong>', val)

    @admin.display(description="Status")
    def status_badge(self, obj):
        colors = {
            'new': ('#721c24', '#f8d7da'),
            'contacted': ('#0c5460', '#d1ecf1'),
            'sample_sent': ('#383d41', '#e2e3e5'),
            'quoted': ('#856404', '#fff3cd'),
            'confirmed': ('#155724', '#d4edda'),
            'completed': ('#155724', '#c3e6cb'),
            'cancelled': ('#383d41', '#f0f0f0'),
        }
        text_color, bg_color = colors.get(obj.status, ('#333', '#eee'))
        return format_html(
            '<span style="padding: 4px 10px; border-radius: 12px; '
            'color: {}; background: {}; font-weight: 600; font-size: 11px; white-space: nowrap;">'
            '{}</span>',
            text_color,
            bg_color,
            obj.get_status_display()
        )

    @admin.action(description="Export Selected Enquiries to CSV")
    def export_enquiries_csv(self, request, queryset):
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
            'Submitted Date',
            'Customer Message',
            'Staff Notes',
        ])
        for enq in queryset:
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
                enq.customer_message,
                enq.admin_notes,
            ])
        return response

    @admin.action(description="Update Status: Customer Contacted")
    def mark_as_contacted(self, request, queryset):
        updated = queryset.update(status='contacted')
        self.message_user(request, f"{updated} enquiry(ies) updated to 'Customer Contacted'.")

    @admin.action(description="Update Status: Sample Sent")
    def mark_as_sample_sent(self, request, queryset):
        updated = queryset.update(status='sample_sent')
        self.message_user(request, f"{updated} enquiry(ies) updated to 'Sample Sent'.")

    @admin.action(description="Update Status: Quotation Provided")
    def mark_as_quoted(self, request, queryset):
        updated = queryset.update(status='quoted')
        self.message_user(request, f"{updated} enquiry(ies) updated to 'Quotation Provided'.")

    @admin.action(description="Update Status: Order Confirmed")
    def mark_as_confirmed(self, request, queryset):
        updated = queryset.update(status='confirmed')
        self.message_user(request, f"{updated} enquiry(ies) updated to 'Order Confirmed'.")

    @admin.action(description="Update Status: Printing Completed")
    def mark_as_completed(self, request, queryset):
        updated = queryset.update(status='completed')
        self.message_user(request, f"{updated} enquiry(ies) updated to 'Printing Completed'.")


# ==============================================================================
# CONTACT ENQUIRY ADMIN
# ==============================================================================
@admin.register(ContactEnquiry)
class ContactEnquiryAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'phone',
        'email',
        'subject',
        'status_badge',
        'created_at',
    )
    list_filter = ('status', 'subject', 'created_at')
    search_fields = ('name', 'phone', 'email', 'message')
    readonly_fields = (
        'name',
        'email',
        'phone',
        'subject',
        'message',
        'created_at',
    )

    fieldsets = (
        ("Enquiry Details", {
            'fields': (
                'name',
                'email',
                'phone',
                'subject',
                'message',
                'created_at',
            )
        }),
        ("Processing Status & Staff Notes", {
            'fields': (
                'status',
                'admin_notes',
            )
        }),
    )

    actions = ['mark_in_progress', 'mark_resolved']

    @admin.display(description="Status")
    def status_badge(self, obj):
        colors = {
            'new': ('#721c24', '#f8d7da'),
            'in_progress': ('#856404', '#fff3cd'),
            'resolved': ('#155724', '#d4edda'),
        }
        text_color, bg_color = colors.get(obj.status, ('#333', '#eee'))
        return format_html(
            '<span style="padding: 3px 9px; border-radius: 10px; '
            'color: {}; background: {}; font-weight: 600; font-size: 11px;">'
            '{}</span>',
            text_color,
            bg_color,
            obj.get_status_display()
        )

    @admin.action(description="Mark selected messages as In Progress")
    def mark_in_progress(self, request, queryset):
        updated = queryset.update(status='in_progress')
        self.message_user(request, f"{updated} message(s) marked as In Progress.")

    @admin.action(description="Mark selected messages as Resolved")
    def mark_resolved(self, request, queryset):
        updated = queryset.update(status='resolved')
        self.message_user(request, f"{updated} message(s) marked as Resolved.")
