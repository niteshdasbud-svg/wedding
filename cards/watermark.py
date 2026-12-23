"""
Watermarking utility for Laxmi Printing Press / Royal Wedding Cards.
Protects wedding card designs with a subtle, elegant watermark
while preserving artwork beauty for customers.
"""

import io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from django.core.files.base import ContentFile
from django.conf import settings

# Watermark branding text
DEFAULT_WATERMARK_TEXT = getattr(settings, 'WATERMARK_TEXT', 'Laxmi Printing Press')
DEFAULT_WATERMARK_SUBTEXT = getattr(settings, 'WATERMARK_SUBTEXT', 'Sample Preview')

# Maximum web preview dimension (downscales print-quality files)
MAX_PREVIEW_DIMENSION = 1200


def apply_watermark(source_image, text=None, subtext=None):
    """
    Applies a clean, subtle semi-transparent watermark to the image.
    Preserves visual aesthetics while discouraging unauthorized commercial reuse.
    Returns a ContentFile with the optimized JPEG/PNG watermarked image.
    """
    text = text or DEFAULT_WATERMARK_TEXT
    subtext = subtext or DEFAULT_WATERMARK_SUBTEXT

    # Open image
    if isinstance(source_image, (str, Path)):
        img = Image.open(str(source_image))
    else:
        # File-like object (ImageField / UploadedFile)
        source_image.seek(0)
        img = Image.open(source_image)

    orig_format = img.format or 'JPEG'
    img = img.convert('RGBA')

    # Downscale print-quality originals for public web preview
    width, height = img.size
    if width > MAX_PREVIEW_DIMENSION or height > MAX_PREVIEW_DIMENSION:
        if width >= height:
            new_w = MAX_PREVIEW_DIMENSION
            new_h = int(height * (MAX_PREVIEW_DIMENSION / width))
        else:
            new_h = MAX_PREVIEW_DIMENSION
            new_w = int(width * (MAX_PREVIEW_DIMENSION / height))
        img = img.resize((new_w, new_h), resample=Image.Resampling.LANCZOS)
        width, height = img.size

    # Font sizing adapted to image resolution
    font_size = max(22, int(width / 15))
    small_font_size = max(11, int(width / 32))

    font = None
    small_font = None

    # Try common system fonts on Windows or fallback to default
    font_candidates = [
        'arial.ttf', 'calibri.ttf', 'georgia.ttf', 'times.ttf',
        'C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/georgia.ttf'
    ]
    for font_name in font_candidates:
        try:
            font = ImageFont.truetype(font_name, size=font_size)
            small_font = ImageFont.truetype(font_name, size=small_font_size)
            break
        except Exception:
            continue

    if font is None:
        font = ImageFont.load_default()
        small_font = ImageFont.load_default()

    # Create stamp overlay large enough for rotation
    stamp_size = max(width, height) * 2
    stamp = Image.new('RGBA', (stamp_size, stamp_size), (0, 0, 0, 0))
    stamp_draw = ImageDraw.Draw(stamp)

    # Calculate text dimensions
    bbox = stamp_draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    cx = stamp_size // 2
    cy = stamp_size // 2

    # Draw subtle diagonal watermark across center (gentle spacing, low opacity)
    offsets = [(-int(stamp_size * 0.16)), int(stamp_size * 0.16)] if height > width else [0]

    for offset_y in offsets:
        x_pos = cx - tw // 2
        y_pos = cy - th // 2 + offset_y

        # Very light drop shadow (alpha 25)
        stamp_draw.text((x_pos + 1, y_pos + 1), text, font=font, fill=(0, 0, 0, 25))
        # Soft semi-transparent white text (alpha 52 - subtle & readable)
        stamp_draw.text((x_pos, y_pos), text, font=font, fill=(255, 255, 255, 52))

        if subtext:
            s_bbox = stamp_draw.textbbox((0, 0), subtext, font=small_font)
            sw = s_bbox[2] - s_bbox[0]
            sx_pos = cx - sw // 2
            sy_pos = y_pos + th + 6
            stamp_draw.text((sx_pos, sy_pos), subtext, font=small_font, fill=(240, 220, 180, 55))

    # Rotate 30 degrees
    rotated = stamp.rotate(30, resample=Image.Resampling.BICUBIC)

    # Crop to image size
    left = (stamp_size - width) // 2
    top = (stamp_size - height) // 2
    cropped = rotated.crop((left, top, left + width, top + height))

    # Add subtle bottom watermark attribution
    corner_draw = ImageDraw.Draw(cropped)
    corner_text = f"© {text}"
    c_bbox = corner_draw.textbbox((0, 0), corner_text, font=small_font)
    cw = c_bbox[2] - c_bbox[0]
    corner_draw.text((width - cw - 16, height - 26), corner_text, font=small_font, fill=(255, 255, 255, 90))

    # Merge with original image
    watermarked = Image.alpha_composite(img, cropped)

    # Composite onto clean white background and save as optimized JPEG for fast web loading
    rgb_background = Image.new('RGB', watermarked.size, (255, 255, 255))
    rgb_background.paste(watermarked, mask=watermarked.split()[3])

    buffer = io.BytesIO()
    rgb_background.save(buffer, format='JPEG', quality=85, optimize=True, progressive=True)

    buffer.seek(0)
    return ContentFile(buffer.getvalue(), name="preview.jpg")
