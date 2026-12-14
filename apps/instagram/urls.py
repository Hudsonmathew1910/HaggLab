from django.urls import path

from . import views

urlpatterns = [
    path('api/instagram/webhook/', views.webhook, name='instagram_webhook'),
]
