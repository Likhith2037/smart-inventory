"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.views.generic import TemplateView
from inventory.authentication import LoginView
from inventory import accounts, catalog, integrations, reporting, api_docs
from inventory.health import readiness

from inventory.purchasing import forecast_view, order_action_view, purchase_orders_view
from inventory.views import (
    LowStockListView,
    ProductListView,
    issue_stock_view,
    product_archive_view,
    product_image_upload_view,
    product_image_view,
    product_update_view,
    receive_stock_view,
    receipt_import_view,
    stock_detail_view,
    stock_page,
)


def health(request):
    return JsonResponse({"status": "ok"})


FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="7" fill="#006455"/>'
    '<path d="M8 11.5L16 7l8 4.5v9L16 25l-8-4.5v-9zm8 1.8l5.5-3.1L16 7.1l-5.5 3.1L16 13.3z" fill="#fff"/>'
    "</svg>"
)


def favicon(request):
    return HttpResponse(FAVICON_SVG, content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


urlpatterns = [
    path("favicon.ico", favicon, name="favicon"),
    path("api-docs/", api_docs.docs),
    path("api/schema/", api_docs.schema),
    path("", TemplateView.as_view(template_name="inventory/portal.html"), name="portal"),
    path("reset-password/", TemplateView.as_view(template_name="inventory/reset_password.html"), name="reset-page"),
    path("api/auth/logout/", accounts.logout),
    path("api/auth/me/", accounts.me),
    path("api/auth/password-reset/", accounts.reset_request),
    path("api/auth/password-reset/confirm/", accounts.reset_confirm),
    path("api/admin/users/", accounts.users),
    path("api/admin/audit/", accounts.audit_log),
    path("api/stock/", catalog.stock_list),
    path("api/stock/<int:balance_id>/threshold/", catalog.set_threshold, name="stock-threshold"),
    path("api/products/<int:product_id>/delete/", catalog.delete_product),
    path("api/reports/stock.pdf", reporting.stock_report, {"filetype": "pdf"}),
    path("api/reports/stock.xlsx", reporting.stock_report, {"filetype": "xlsx"}),
    path("api/integrations/currency/", integrations.currency),
    path("api/chat/", integrations.stock_helper),
    path("api/ready/", readiness),

    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/login/", LoginView.as_view(), name="login"),
    path("api/stock/<int:balance_id>/", stock_detail_view, name="stock-detail"),
    path("api/stock/<int:balance_id>/issues/", issue_stock_view, name="issue-stock"),
    path("stock/<int:balance_id>/", stock_page, name="stock-page"),
    path("api/products/", ProductListView.as_view(), name="product-list"),
    path("api/products/image/", product_image_upload_view, name="product-image-upload"),
    path(
        "api/products/<int:product_id>/image/",
        product_image_view,
        name="product-image",
    ),
    path("api/products/<int:product_id>/", product_update_view, name="product-update"),
    path("api/products/<int:product_id>/archive/", product_archive_view, name="product-archive"),
    path(
        "api/stock/<int:balance_id>/receipts/",
        receive_stock_view,
        name="receive-stock",
    ),
    path("api/stock/receipt-imports/", receipt_import_view, name="receipt-import"),
    path("api/low-stock/", LowStockListView.as_view(), name="low-stock-legacy"),
    path("api/dashboard/low-stock/", LowStockListView.as_view(), name="low-stock"),
    path("api/forecasts/", forecast_view, name="inventory-forecast"),
    path("api/purchase-orders/", purchase_orders_view, name="purchase-orders"),
    path(
        "api/purchase-orders/<int:order_id>/actions/",
        order_action_view,
        name="purchase-order-action",
    ),
    path(
        "orders/",
        TemplateView.as_view(template_name="inventory/purchasing.html"),
        name="purchasing",
    ),
    path(
        "dashboard/",
        TemplateView.as_view(template_name="inventory/low_stock_dashboard.html"),
        name="dashboard",
    ),
]
