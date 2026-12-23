from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),

    path('our-cards/', views.our_cards, name='our_cards'),
    path(
        'our-cards/<str:card_id>/',
        views.card_detail,
        name='card_detail'
    ),

    # Protected view: Only authenticated staff can download original master artwork
    path(
        'cards/original/<str:card_id>/',
        views.download_original_card_image,
        name='download_original_image'
    ),

    path('cart/', views.enquiry_cart, name='enquiry_cart'),
    path(
        'cart/add/<str:card_id>/',
        views.add_to_cart,
        name='add_to_cart'
    ),
    path(
        'cart/update/<str:card_id>/',
        views.update_cart,
        name='update_cart'
    ),
    path(
        'cart/remove/<str:card_id>/',
        views.remove_from_cart,
        name='remove_from_cart'
    ),
    path(
        'cart/success/<str:enquiry_number>/',
        views.enquiry_success,
        name='enquiry_success'
    ),

    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('track-enquiry/', views.track_enquiry, name='track_enquiry'),
]
