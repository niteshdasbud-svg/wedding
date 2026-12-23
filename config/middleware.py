"""
Security Middleware for Royal Wedding Cards.
Adds Content Security Policy (CSP), Permissions Policy headers,
and Client-to-Admin access isolation.
"""
from django.shortcuts import redirect
from django.contrib import messages


class SecurityHeadersMiddleware:
    """
    Middleware that adds custom security headers to every response,
    including Content-Security-Policy (CSP) and Permissions-Policy.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Content Security Policy (CSP)
        csp_directives = [
            "default-src 'self'",
            "img-src 'self' data: https: blob:",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
            "font-src 'self' https://fonts.gstatic.com",
            "script-src 'self' 'unsafe-inline'",
            "connect-src 'self'",
            "frame-ancestors 'none'",
            "form-action 'self' https://wa.me",
            "base-uri 'self'",
        ]
        response['Content-Security-Policy'] = "; ".join(csp_directives)

        # Permissions Policy: Disables unnecessary browser APIs
        response['Permissions-Policy'] = (
            "geolocation=(), microphone=(), camera=(), payment=()"
        )

        return response


class ClientAdminRedirectMiddleware:
    """
    Isolation Middleware:
    1. If ANY user visits /admin or /admin/ (the default Django administration path),
       redirect them immediately to the client storefront home page ('/').
    2. If a non-staff client tries to access custom admin (/admin-panel/ or /admin-login/),
       redirect them immediately to the client storefront home page ('/').
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        norm_path = request.path.rstrip('/')

        # 1. Any request to /admin or /admin/ redirects to client home
        if norm_path == '/admin' or request.path.startswith('/admin/'):
            return redirect('home')

        # 2. Logged-in non-staff client accessing admin portal is redirected to client home
        if hasattr(request, 'user') and request.user.is_authenticated and not request.user.is_staff:
            if request.path.startswith('/admin-panel/') or request.path.startswith('/admin-login/'):
                return redirect('home')

        return self.get_response(request)
