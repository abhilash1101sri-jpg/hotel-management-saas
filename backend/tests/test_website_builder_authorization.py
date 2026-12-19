from fastapi.routing import APIRoute

from hotel_management.api.dependencies import get_tenant_database
from hotel_management.api.website_builder import company_router, public_router


def test_company_website_routes_require_tenant_context_and_permissions() -> None:
    routes = [route for route in company_router.routes if isinstance(route, APIRoute)]

    assert routes
    for route in routes:
        dependencies = {dependency.call for dependency in route.dependant.dependencies}
        assert get_tenant_database in dependencies, route.path
        assert any(
            getattr(dependency, "__name__", "") == "dependency"
            for dependency in dependencies
        ), route.path


def test_public_website_routes_do_not_accept_tenant_ids_from_callers() -> None:
    routes = [route for route in public_router.routes if isinstance(route, APIRoute)]

    assert routes
    assert all(
        not any(
            dependency.call is get_tenant_database
            or getattr(dependency.call, "__name__", "") == "require_permission"
            for dependency in route.dependant.dependencies
        )
        for route in routes
    )


def test_public_directory_route_precedes_tenant_slug_route() -> None:
    paths = [
        route.path for route in public_router.routes if isinstance(route, APIRoute)
    ]

    assert paths.index("/api/v1/public/websites/directory") < paths.index(
        "/api/v1/public/websites/{tenant_slug}"
    )


def test_contact_inbox_requires_explicit_read_permission() -> None:
    route = next(
        route
        for route in company_router.routes
        if isinstance(route, APIRoute) and route.path.endswith("/contacts")
    )

    permission_dependencies = [
        dependency
        for dependency in route.dependant.dependencies
        if getattr(dependency.call, "__name__", "") == "dependency"
    ]
    closure_values: list[object] = []
    for permission_dependency in permission_dependencies:
        if permission_dependency.call.__closure__:
            closure_values.extend(
                cell.cell_contents
                for cell in permission_dependency.call.__closure__
                if cell.cell_contents is not None
            )

    def flatten(value: object) -> list[object]:
        if isinstance(value, tuple):
            return [item for entry in value for item in flatten(entry)]
        return [value]

    assert "website.contacts.read" in [
        item for value in closure_values for item in flatten(value)
    ]
