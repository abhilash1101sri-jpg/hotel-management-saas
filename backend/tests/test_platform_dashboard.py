from hotel_management.api.platform_dashboard_schemas import PlatformDashboardResponse
from hotel_management.main import create_app


def test_platform_dashboard_response_serializes_camel_case_contract() -> None:
    response = PlatformDashboardResponse(
        tenants_total=2,
        tenants_active=2,
        tenants_suspended=0,
        companies_total=2,
        companies_active=2,
        properties_total=1,
        bookings_total=3,
        subscriptions_active=1,
    )

    assert response.model_dump(by_alias=True) == {
        "tenantsTotal": 2,
        "tenantsActive": 2,
        "tenantsSuspended": 0,
        "companiesTotal": 2,
        "companiesActive": 2,
        "propertiesTotal": 1,
        "bookingsTotal": 3,
        "subscriptionsActive": 1,
    }


def test_super_admin_api_registers_all_requested_management_routes() -> None:
    paths = create_app().openapi()["paths"]

    assert "/api/v1/super-admin/website-templates" in paths
    assert "/api/v1/super-admin/usage" in paths
    assert "/api/v1/super-admin/reports/overview" in paths
    assert "/api/v1/super-admin/audit-logs" in paths
    assert "/api/v1/super-admin/tenants" in paths
    assert "/api/v1/auth/change-password" in paths


def test_company_reports_and_export_routes_are_registered() -> None:
    paths = create_app().openapi()["paths"]

    assert "/api/v1/company-admin/reports/capabilities" in paths
    assert "/api/v1/company-admin/reports/{report_type}" in paths
    assert "/api/v1/company-admin/reports/{report_type}/exports" in paths
    assert "/api/v1/company-admin/reports/exports/{job_id}/download" in paths
