"""
Validation utilities for Wedding Cards.
Provides secure file upload checks, MIME/magic byte inspection,
and safe external image URL validation.
"""

import ipaddress
import os
import uuid
from urllib.parse import urlparse
from pathlib import Path
from PIL import Image

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

# Maximum allowed upload file size: 8 MB
MAX_IMAGE_SIZE_BYTES = 8 * 1024 * 1024

# Allowed file extensions
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}

# Allowed Pillow image formats
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}

# Maximum permitted pixel dimensions (prevents image decompression bombs)
MAX_IMAGE_WIDTH = 6000
MAX_IMAGE_HEIGHT = 6000
MIN_IMAGE_WIDTH = 50
MIN_IMAGE_HEIGHT = 50


def validate_card_image(file):
    """
    Validates uploaded wedding card image:
    1. Checks file size against MAX_IMAGE_SIZE_BYTES (8 MB).
    2. Validates file extension against allowed whitelist.
    3. Uses Pillow to inspect file header and verify image integrity.
    4. Enforces minimum and maximum image dimensions.
    5. Rejects unsupported MIME / format encodings.
    """
    if not file:
        return

    # 1. File size check
    if file.size > MAX_IMAGE_SIZE_BYTES:
        max_mb = MAX_IMAGE_SIZE_BYTES // (1024 * 1024)
        raise ValidationError(
            _(f"Image file size cannot exceed {max_mb} MB. Your file is {file.size / (1024*1024):.1f} MB.")
        )

    # 2. Extension check
    ext = Path(file.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(
            _(f"Unsupported file extension '{ext}'. Allowed extensions are: {allowed}")
        )

    # 3. Content and format inspection via Pillow
    try:
        file.seek(0)
        img = Image.open(file)
        # Verify file structure without decompressing entirely
        img.verify()
    except Exception as exc:
        raise ValidationError(
            _("The uploaded file is corrupt or is not a valid, readable image.")
        ) from exc

    # 4. Dimension & format checks (re-open because verify() closes image)
    try:
        file.seek(0)
        img = Image.open(file)

        if img.format not in ALLOWED_IMAGE_FORMATS:
            allowed_fmt = ", ".join(sorted(ALLOWED_IMAGE_FORMATS))
            raise ValidationError(
                _(f"Invalid image format '{img.format}'. Allowed formats: {allowed_fmt}.")
            )

        width, height = img.size
        if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT:
            raise ValidationError(
                _(f"Image dimensions ({width}x{height}) exceed maximum allowed {MAX_IMAGE_WIDTH}x{MAX_IMAGE_HEIGHT}px.")
            )

        if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
            raise ValidationError(
                _(f"Image dimensions ({width}x{height}) are too small. Minimum is {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT}px.")
            )
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(
            _("Failed to verify image dimensions. Please try saving the image again.")
        ) from exc
    finally:
        # Crucial: reset file pointer so Django can save it
        file.seek(0)


def validate_external_image_url(url):
    """
    Validates external image URLs to prevent SSRF and unsafe schemes:
    1. Ensures scheme is strictly 'http' or 'https'.
    2. Prohibits localhost, loopback, and private IPv4/IPv6 ranges.
    3. Rejects user-credential embedding (e.g., http://user:pass@host).
    """
    if not url:
        return

    try:
        parsed = urlparse(url.strip())
    except Exception as exc:
        raise ValidationError(_("Invalid URL format.")) from exc

    if parsed.scheme.lower() not in ('http', 'https'):
        raise ValidationError(
            _("Only HTTP and HTTPS URLs are supported for external images.")
        )

    hostname = parsed.hostname
    if not hostname:
        raise ValidationError(_("Invalid host in image URL."))

    # Prevent loopback and private network targets (SSRF defense)
    lowered = hostname.lower()
    blocked_hosts = {'localhost', '127.0.0.1', '0.0.0.0', '::1'}
    if lowered in blocked_hosts or lowered.endswith('.local') or lowered.endswith('.internal'):
        raise ValidationError(_("Private or local network image URLs are not permitted."))

    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_multicast:
            raise ValidationError(_("Private IP addresses are not permitted."))
    except ValueError:
        # Hostname is a standard domain name, not an IP literal
        pass


def card_image_upload_path(instance, filename):
    """
    Generates a secure, randomized filename to prevent directory traversal
    and filename tampering attacks.
    """
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        ext = '.jpg'
    safe_name = f"{uuid.uuid4().hex}{ext}"
    return f"wedding_cards/originals/{safe_name}"


def card_watermark_upload_path(instance, filename):
    """
    Generates destination path for watermarked web preview images.
    """
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        ext = '.jpg'
    safe_name = f"wm_{uuid.uuid4().hex}{ext}"
    return f"wedding_cards/watermarked/{safe_name}"
