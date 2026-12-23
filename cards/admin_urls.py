from django.urls import path
from . import admin_views

urlpatterns = [
    # Dedicated Staff Login & Logout
    path('admin-login/', admin_views.admin_login_view, name='admin_login'),
    path('admin-logout/', admin_views.admin_logout_view, name='admin_logout'),

    # Admin Dashboard
    path('admin-panel/', admin_views.admin_dashboard, name='custom_admin_dashboard'),

    # Wedding Cards Management
    path('admin-panel/cards/', admin_views.cards_list, name='custom_admin_cards'),
    path('admin-panel/cards/add/', admin_views.card_create, name='custom_admin_card_add'),
    path('admin-panel/cards/edit/<str:card_id>/', admin_views.card_edit, name='custom_admin_card_edit'),
    path('admin-panel/cards/delete/<str:card_id>/', admin_views.card_delete, name='custom_admin_card_delete'),
    path('admin-panel/cards/toggle/<str:card_id>/', admin_views.card_toggle_availability, name='custom_admin_card_toggle'),
    path('admin-panel/cards/watermark/<str:card_id>/', admin_views.card_regenerate_watermark, name='custom_admin_card_watermark'),

    # Categories Management
    path('admin-panel/categories/', admin_views.categories_list, name='custom_admin_categories'),
    path('admin-panel/categories/edit/<int:category_id>/', admin_views.category_edit, name='custom_admin_category_edit'),
    path('admin-panel/categories/delete/<int:category_id>/', admin_views.category_delete, name='custom_admin_category_delete'),

    # Enquiries Pipeline
    path('admin-panel/enquiries/', admin_views.enquiries_list, name='custom_admin_enquiries'),
    path('admin-panel/enquiries/export/csv/', admin_views.enquiries_export_csv, name='custom_admin_enquiries_export'),
    path('admin-panel/enquiries/<str:enquiry_number>/', admin_views.enquiry_detail, name='custom_admin_enquiry_detail'),

    # Customer Messages
    path('admin-panel/contacts/', admin_views.contacts_list, name='custom_admin_contacts'),
    path('admin-panel/contacts/<int:contact_id>/', admin_views.contact_detail, name='custom_admin_contact_detail'),
    path('admin-panel/contacts/<int:contact_id>/delete/', admin_views.contact_delete, name='custom_admin_contact_delete'),
]
