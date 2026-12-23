from django import forms
from django.utils.text import slugify
from .models import WeddingCard, Category, WeddingCardEnquiry, ContactEnquiry
from .validators import validate_card_image, validate_external_image_url


class AdminLoginForm(forms.Form):
    """Secure staff login form."""
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'adm-form-input',
            'placeholder': 'Enter admin username',
            'autocomplete': 'username',
            'autofocus': 'autofocus',
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'adm-form-input',
            'placeholder': 'Enter secret password',
            'autocomplete': 'current-password',
            'id': 'id_password',
        })
    )


class WeddingCardAdminForm(forms.ModelForm):
    """Add / Edit wedding card form with safe image validation."""
    class Meta:
        model = WeddingCard
        fields = [
            'card_id',
            'name',
            'category',
            'price',
            'is_available',
            'description',
            'image',
            'image_url',
        ]
        widgets = {
            'card_id': forms.TextInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'e.g. 004, RWC-104',
            }),
            'name': forms.TextInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'e.g. Royal Gold Floral Invitation',
            }),
            'category': forms.Select(attrs={
                'class': 'adm-form-select',
            }),
            'price': forms.NumberInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'e.g. 45.00',
                'step': '0.50',
            }),
            'is_available': forms.CheckboxInput(attrs={
                'style': 'transform: scale(1.3); margin-right: 8px;',
            }),
            'description': forms.Textarea(attrs={
                'class': 'adm-form-textarea',
                'rows': 4,
                'placeholder': 'Paper texture, dimensions, embossing and box specifications...',
            }),
            'image': forms.ClearableFileInput(attrs={
                'class': 'adm-form-input',
                'id': 'id_image',
                'accept': 'image/jpeg,image/png,image/webp',
            }),
            'image_url': forms.URLInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'https://... (Optional fallback external image)',
            }),
        }

    def clean_card_id(self):
        card_id = self.cleaned_data['card_id'].strip()
        if not card_id:
            raise forms.ValidationError("Card ID cannot be blank.")
        # Ensure unique check works for both create and update
        qs = WeddingCard.objects.filter(card_id__iexact=card_id)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f"A wedding card with ID '{card_id}' already exists.")
        return card_id


class CategoryAdminForm(forms.ModelForm):
    """Add / Edit collection category."""
    class Meta:
        model = Category
        fields = ['name', 'slug', 'description', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'e.g. Floral Luxury, Box Invitations',
            }),
            'slug': forms.TextInput(attrs={
                'class': 'adm-form-input',
                'placeholder': 'auto-generated if left empty (e.g. floral-luxury)',
            }),
            'description': forms.Textarea(attrs={
                'class': 'adm-form-textarea',
                'rows': 3,
                'placeholder': 'Short summary of this wedding collection...',
            }),
            'is_active': forms.CheckboxInput(attrs={
                'style': 'transform: scale(1.3); margin-right: 8px;',
            }),
        }

    def clean_slug(self):
        slug = self.cleaned_data.get('slug', '').strip()
        if not slug:
            slug = slugify(self.cleaned_data.get('name', ''))
        qs = Category.objects.filter(slug=slug)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f"Category slug '{slug}' already exists. Please choose a different slug.")
        return slug


class EnquiryStatusUpdateForm(forms.ModelForm):
    """Update pipeline stage and internal staff call notes."""
    class Meta:
        model = WeddingCardEnquiry
        fields = ['status', 'admin_notes']
        widgets = {
            'status': forms.Select(attrs={
                'class': 'adm-form-select',
            }),
            'admin_notes': forms.Textarea(attrs={
                'class': 'adm-form-textarea',
                'rows': 4,
                'placeholder': 'Log phone conversations, quotation discounts, sample dispatch date, courier tracking...',
            }),
        }


class ContactStatusUpdateForm(forms.ModelForm):
    """Update general customer message status and staff notes."""
    class Meta:
        model = ContactEnquiry
        fields = ['status', 'admin_notes']
        widgets = {
            'status': forms.Select(attrs={
                'class': 'adm-form-select',
            }),
            'admin_notes': forms.Textarea(attrs={
                'class': 'adm-form-textarea',
                'rows': 3,
                'placeholder': 'Log response date and customer requirements...',
            }),
        }
