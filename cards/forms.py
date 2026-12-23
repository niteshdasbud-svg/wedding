import re
from django import forms
from django.core.exceptions import ValidationError
from .models import ContactEnquiry, WeddingCardEnquiry


class EnquiryCheckoutForm(forms.Form):
    """
    Customer quotation & enquiry submission form.
    Includes bot-detection honeypot and clean input validation.
    """
    customer_name = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Your Full Name *',
            'class': 'form-input',
            'autocomplete': 'name',
        })
    )
    customer_phone = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Mobile / WhatsApp Number (10 digits) *',
            'class': 'form-input',
            'autocomplete': 'tel',
            'type': 'tel',
        })
    )
    customer_email = forms.EmailField(
        max_length=254,
        required=False,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Email Address (Optional)',
            'class': 'form-input',
            'autocomplete': 'email',
        })
    )
    wedding_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'class': 'form-input',
            'type': 'date',
        })
    )
    event_city = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Wedding / Delivery City (e.g. Surat, Mumbai)',
            'class': 'form-input',
        })
    )
    customer_message = forms.CharField(
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={
            'placeholder': 'Special requests (paper finish, custom text, religious symbols, sample request)...',
            'class': 'form-textarea',
            'rows': 3,
        })
    )
    # Anti-bot honeypot field (must remain empty for human visitors)
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'visually-hidden-hp',
            'tabindex': '-1',
            'autocomplete': 'off',
        })
    )

    def clean_website(self):
        val = self.cleaned_data.get('website', '').strip()
        if val:
            raise ValidationError("Spam bot detected.")
        return val

    def clean_customer_name(self):
        name = self.cleaned_data.get('customer_name', '').strip()
        if not name:
            raise ValidationError("Please provide your name.")
        # Sanitize against HTML/script injection attempts
        if '<' in name or '>' in name:
            raise ValidationError("Invalid characters detected in name.")
        return name

    def clean_customer_phone(self):
        phone = self.cleaned_data.get('customer_phone', '').strip()
        clean_digits = re.sub(r'[\s\-\+\(\)]', '', phone)
        if len(clean_digits) < 10 or len(clean_digits) > 15:
            raise ValidationError("Please enter a valid phone number (10 to 15 digits).")
        return phone


class ContactForm(forms.Form):
    """
    General contact message form with honeypot spam protection.
    """
    name = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Your Full Name *',
            'autocomplete': 'name',
        })
    )
    email = forms.EmailField(
        max_length=254,
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Your Email Address *',
            'autocomplete': 'email',
        })
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Phone Number (Optional)',
            'autocomplete': 'tel',
            'type': 'tel',
        })
    )
    subject = forms.ChoiceField(
        choices=ContactEnquiry.SUBJECT_CHOICES,
        required=False,
        widget=forms.Select()
    )
    message = forms.CharField(
        max_length=3000,
        required=True,
        widget=forms.Textarea(attrs={
            'placeholder': 'Tell us about your requirements, preferred design, quantity or wedding date...',
            'rows': 5,
        })
    )
    # Anti-bot honeypot
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'visually-hidden-hp',
            'tabindex': '-1',
            'autocomplete': 'off',
        })
    )

    def clean_website(self):
        val = self.cleaned_data.get('website', '').strip()
        if val:
            raise ValidationError("Spam bot detected.")
        return val

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise ValidationError("Please provide your name.")
        if '<' in name or '>' in name:
            raise ValidationError("Invalid characters detected in name.")
        return name

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if phone:
            clean_digits = re.sub(r'[\s\-\+\(\)]', '', phone)
            if len(clean_digits) < 10 or len(clean_digits) > 15:
                raise ValidationError("Please enter a valid phone number (at least 10 digits).")
        return phone


class EnquiryTrackForm(forms.Form):
    """Customer self-service enquiry status lookup form (requires ref + phone)."""
    enquiry_number = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. RWC-20261216-123',
            'class': 'form-input',
            'autocomplete': 'off',
        })
    )
    customer_phone = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Registered 10-digit Phone / WhatsApp Number',
            'class': 'form-input',
            'type': 'tel',
            'autocomplete': 'tel',
        })
    )

    def clean_enquiry_number(self):
        ref = self.cleaned_data.get('enquiry_number', '').strip().upper()
        if not ref:
            raise ValidationError("Please enter your Enquiry Reference Number.")
        return ref

    def clean_customer_phone(self):
        phone = self.cleaned_data.get('customer_phone', '').strip()
        digits = re.sub(r'\D', '', phone)
        if len(digits) < 10 or len(digits) > 15:
            raise ValidationError("Please enter a valid 10-digit mobile number.")
        return digits[-10:]
