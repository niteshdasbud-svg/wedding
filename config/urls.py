from django.contrib import admin
from django.urls import path, re_path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse
from django.views.static import serve
from django.contrib.admin.views.decorators import staff_member_required


FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<circle cx="32" cy="32" r="30" fill="#faf8f5" stroke="#8b5e34" stroke-width="4"/>'
    '<text x="32" y="42" text-anchor="middle" font-family="Georgia,serif" '
    'font-size="34" font-weight="bold" fill="#8b5e34">L</text>'
    '</svg>'
)


def favicon_view(request):
    """Serve clean inline SVG favicon so /favicon.ico never returns 404."""
    return HttpResponse(FAVICON_SVG, content_type='image/svg+xml')


@staff_member_required(login_url='admin_login')
def protected_original_media_serve(request, path):
    """
    Staff-only media serving view for original print-ready artworks.
    Ensures raw master files cannot be downloaded directly by public visitors.
    """
    return serve(request, path, document_root=settings.MEDIA_ROOT / 'wedding_cards' / 'originals')


urlpatterns = [
    # Favicon
    path('favicon.ico', favicon_view, name='favicon'),

    # Official Django Built-in Admin Panel (Authenticated staff only)
    path('admin/', admin.site.urls),

    # Protected Original Master Media: Staff authentication required
    re_path(
        r'^media/wedding_cards/originals/(?P<path>.*)$',
        protected_original_media_serve,
        name='protected_original_media'
    ),

    # Custom Admin Portal (Login at /admin-login/, panel at /admin-panel/)
    path('', include('cards.admin_urls')),

    # Public Storefront & Enquiry Cart
    path('', include('cards.urls')),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
