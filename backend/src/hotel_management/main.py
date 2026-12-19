from azure.monitor.opentelemetry import configure_azure_monitor
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from hotel_management.api.auth import router as auth_router
from hotel_management.api.bookings import company_router as company_bookings_router
from hotel_management.api.bookings import public_router as public_bookings_router
from hotel_management.api.company_admin import router as company_admin_router
from hotel_management.api.company_reporting import router as company_reporting_router
from hotel_management.api.finance import router as finance_router
from hotel_management.api.finance import webhook_router as payment_webhook_router
from hotel_management.api.front_desk import router as front_desk_router
from hotel_management.api.health import router as health_router
from hotel_management.api.super_admin import router as super_admin_router
from hotel_management.api.super_admin_companies import router as super_admin_companies_router
from hotel_management.api.super_admin_reporting import router as super_admin_reporting_router
from hotel_management.api.super_admin_subscriptions import (
    router as super_admin_subscriptions_router,
)
from hotel_management.api.super_admin_templates import router as super_admin_templates_router
from hotel_management.api.tenant_admin import router as tenant_admin_router
from hotel_management.api.website_builder import company_router as company_website_router
from hotel_management.api.website_builder import public_router as public_website_router
from hotel_management.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    if app_settings.applicationinsights_connection_string:
        configure_azure_monitor(
            connection_string=app_settings.applicationinsights_connection_string
        )

    application = FastAPI(title=app_settings.app_name, version="0.1.0")
    application.state.settings = app_settings
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-CSRF-Token",
            "X-Admin-Access-Reason",
            "X-Request-ID",
            "X-Tenant-ID",
            "Idempotency-Key",
        ],
    )
    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(super_admin_router)
    application.include_router(super_admin_companies_router)
    application.include_router(super_admin_subscriptions_router)
    application.include_router(super_admin_templates_router)
    application.include_router(super_admin_reporting_router)
    application.include_router(tenant_admin_router)
    application.include_router(company_admin_router)
    application.include_router(company_reporting_router)
    application.include_router(company_bookings_router)
    application.include_router(front_desk_router)
    application.include_router(finance_router)
    application.include_router(payment_webhook_router)
    application.include_router(public_bookings_router)
    application.include_router(company_website_router)
    application.include_router(public_website_router)
    return application


app = create_app()
