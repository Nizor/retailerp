from django.urls import path

from . import views

app_name = "inventory"
urlpatterns = [
    path("products/", views.ProductListView.as_view(), name="product_list"),
    path("products/add/", views.ProductCreateView.as_view(), name="product_add"),
    path(
        "products/<int:pk>/edit/",
        views.ProductUpdateView.as_view(),
        name="product_edit",
    ),
    path("stocks/", views.StockAnalyticsView.as_view(), name="stock_analytics"),
]
