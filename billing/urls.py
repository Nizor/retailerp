from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("", views.BillingOverviewView.as_view(), name="overview"),
    path("checkout/", views.BillingCheckoutView.as_view(), name="checkout"),
    path("callback/", views.BillingCallbackView.as_view(), name="callback"),
    path("paystack/webhook/", views.PaystackWebhookView.as_view(), name="webhook"),
]
