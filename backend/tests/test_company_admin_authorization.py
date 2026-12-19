import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from hotel_management.api.company_admin import router
from hotel_management.api.dependencies import get_tenant_database, require_permission
from hotel_management.api.tenant_admin import router as tenant_admin_router


def test_company_admin_routes_require_tenant_context_and_permission() -> None:
    company_routes = [route for route in router.routes if isinstance(route, APIRoute)]

    assert company_routes
    for route in company_routes:
        dependencies = {dependency.call for dependency in route.dependant.dependencies}
        assert get_tenant_database in dependencies, route.path
        assert any(
            getattr(dependency, "__name__", "") == "dependency"
            for dependency in dependencies
        ), route.path


@pytest.mark.parametrize(
    ("path", "permission"),
    [
        (
            "/api/v1/company-admin/properties/{property_id}/room-type-dashboard",
            ("inventory.read",),
        ),
        (
            "/api/v1/company-admin/properties/{property_id}/room-type-revenue",
            ("finance.read",),
        ),
    ],
)
def test_room_type_dashboard_routes_require_their_data_permissions(
    path: str, permission: tuple[str, ...]
) -> None:
    route = next(
        route
        for route in router.routes
        if isinstance(route, APIRoute) and route.path == path
    )
    permission_dependency = next(
        dependency.call
        for dependency in route.dependant.dependencies
        if dependency.call is not get_tenant_database
    )

    assert permission in [
        cell.cell_contents for cell in permission_dependency.__closure__ or ()
    ]


def test_permission_dependency_rejects_unassigned_permission() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))
    database = SimpleNamespace(
        session=session, context=SimpleNamespace(tenant_id=uuid4(), user_id=uuid4())
    )
    dependency = require_permission("properties.manage")

    with pytest.raises(HTTPException) as error:
        asyncio.run(dependency(database))

    assert error.value.status_code == 403
    session.scalar.assert_awaited_once()


def test_staff_account_creation_requires_tenant_context_and_membership_permission() -> None:
    route = next(
        route
        for route in tenant_admin_router.routes
        if isinstance(route, APIRoute) and route.path == "/api/v1/tenants/staff-accounts"
    )
    dependencies = route.dependant.dependencies

    assert get_tenant_database in {dependency.call for dependency in dependencies}
    permission_dependency = next(
        dependency.call
        for dependency in dependencies
        if dependency.call is not get_tenant_database
    )
    assert ("tenant.memberships.manage",) in [
        cell.cell_contents for cell in permission_dependency.__closure__ or ()
    ]


def test_member_role_assignment_requires_tenant_role_management_permission() -> None:
    route = next(
        route
        for route in tenant_admin_router.routes
        if isinstance(route, APIRoute)
        and route.path == "/api/v1/tenants/members/{user_id}/role"
    )
    dependencies = route.dependant.dependencies

    assert get_tenant_database in {dependency.call for dependency in dependencies}
    permission_dependency = next(
        dependency.call
        for dependency in dependencies
        if dependency.call is not get_tenant_database
    )
    assert ("tenant.roles.manage",) in [
        cell.cell_contents for cell in permission_dependency.__closure__ or ()
    ]


def test_permission_dependency_accepts_assigned_permission() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value="permission-id"))
    database = SimpleNamespace(
        session=session, context=SimpleNamespace(tenant_id=uuid4(), user_id=uuid4())
    )

    assert asyncio.run(require_permission("properties.read")(database)) is None
