import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from sqlalchemy.dialects import postgresql

from hotel_management.api.dependencies import get_tenant_database, require_any_permission
from hotel_management.api.front_desk import router
from hotel_management.db.front_desk_repositories import FrontDeskRepository
from hotel_management.db.tenant import TenantContext, TenantDatabase


def test_any_permission_dependency_accepts_one_assigned_permission() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value="permission-id"))
    database = SimpleNamespace(
        session=session, context=SimpleNamespace(tenant_id=uuid4(), user_id=uuid4())
    )

    result = asyncio.run(require_any_permission("frontdesk.read", "frontdesk.manage")(database))

    assert result is None
    session.scalar.assert_awaited_once()


def test_any_permission_dependency_rejects_unassigned_permissions() -> None:
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))
    database = SimpleNamespace(
        session=session, context=SimpleNamespace(tenant_id=uuid4(), user_id=uuid4())
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(require_any_permission("housekeeping.read", "housekeeping.manage")(database))

    assert error.value.status_code == 403
    session.scalar.assert_awaited_once()


def test_any_permission_dependency_requires_at_least_one_permission() -> None:
    with pytest.raises(ValueError, match="At least one permission code"):
        require_any_permission()


def test_capabilities_route_requires_verified_tenant_membership() -> None:
    route = next(
        route
        for route in router.routes
        if isinstance(route, APIRoute) and route.path.endswith("/capabilities")
    )
    dependencies = {dependency.call for dependency in route.dependant.dependencies}

    assert get_tenant_database in dependencies
    assert not any(
        getattr(dependency, "__name__", "") == "dependency" for dependency in dependencies
    )


@pytest.mark.parametrize(
    ("path", "permission_code"),
    [
        (
            "/api/v1/company-admin/front-desk/staff/tasks",
            ("housekeeping.task.update", "maintenance.task.update"),
        ),
        (
            "/api/v1/company-admin/front-desk/staff/housekeeping/tasks/{task_id}/status",
            ("housekeeping.task.update",),
        ),
        (
            "/api/v1/company-admin/front-desk/staff/maintenance/work-orders/{order_id}/status",
            ("maintenance.task.update",),
        ),
    ],
)
def test_staff_task_routes_require_task_permissions(
    path: str, permission_code: tuple[str, ...]
) -> None:
    route = next(
        route
        for route in router.routes
        if isinstance(route, APIRoute) and route.path == path
    )
    dependencies = route.dependant.dependencies

    assert get_tenant_database in {dependency.call for dependency in dependencies}
    permission_dependency = next(
        dependency.call
        for dependency in dependencies
        if getattr(dependency.call, "__name__", "") == "dependency"
    )
    assert permission_code in [
        cell.cell_contents for cell in permission_dependency.__closure__ or ()
    ]


@pytest.mark.parametrize(
    ("method_name", "task_id_name"),
    [
        ("transition_housekeeping", "task_id"),
        ("transition_maintenance", "order_id"),
    ],
)
def test_staff_cannot_transition_another_members_assigned_task(
    method_name: str, task_id_name: str
) -> None:
    actor_id, other_user_id, tenant_id, task_id = uuid4(), uuid4(), uuid4(), uuid4()
    session = SimpleNamespace()
    repository = FrontDeskRepository(
        TenantDatabase(
            session=session,
            context=TenantContext(user_id=actor_id, tenant_id=tenant_id, company_id=uuid4()),
        )
    )
    record = SimpleNamespace(assigned_to_user_id=other_user_id, status="assigned")
    getter = (
        "get_housekeeping_task" if method_name == "transition_housekeeping"
        else "get_maintenance_work_order"
    )
    setattr(repository, getter, AsyncMock(return_value=record))

    result = asyncio.run(
        getattr(repository, method_name)(
            task_id,
            "in_progress",
            "Starting this task.",
            assigned_user_id=actor_id,
        )
    )

    assert result is None
    assert record.status == "assigned"


def test_assignee_query_excludes_tenant_owners() -> None:
    tenant_id = uuid4()
    session = SimpleNamespace(execute=AsyncMock(return_value=[]))
    repository = FrontDeskRepository(
        TenantDatabase(
            session=session,
            context=TenantContext(user_id=uuid4(), tenant_id=tenant_id, company_id=uuid4()),
        )
    )

    assert asyncio.run(repository.list_assignees("housekeeping.task.update")) == []

    statement = session.execute.await_args.args[0]
    query = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "tenant_owner" in query
    assert "housekeeping.task.update" in query
    assert "NOT (EXISTS" in query


def test_assignee_permission_check_builds_an_exists_query() -> None:
    user_id, tenant_id = uuid4(), uuid4()
    session = SimpleNamespace(scalar=AsyncMock(return_value=True))
    repository = FrontDeskRepository(
        TenantDatabase(
            session=session,
            context=TenantContext(user_id=uuid4(), tenant_id=tenant_id, company_id=uuid4()),
        )
    )

    assert asyncio.run(
        repository._assignee_has_permission(user_id, "housekeeping.task.update")
    )

    statement = session.scalar.await_args.args[0]
    query = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "EXISTS" in query
    assert "user_memberships.tenant_id" in query
    assert str(tenant_id) in query
    assert str(user_id) in query
    assert "housekeeping.task.update" in query


def test_assigned_task_queries_are_scoped_to_user_and_tenant() -> None:
    user_id, tenant_id = uuid4(), uuid4()
    session = SimpleNamespace(execute=AsyncMock(side_effect=[[], []]))
    repository = FrontDeskRepository(
        TenantDatabase(
            session=session,
            context=TenantContext(user_id=user_id, tenant_id=tenant_id, company_id=uuid4()),
        )
    )

    assert asyncio.run(repository.list_assigned_tasks(user_id)) == []

    queries = [
        str(
            call.args[0].compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        for call in session.execute.await_args_list
    ]
    assert len(queries) == 2
    assert all(str(tenant_id) in query for query in queries)
    assert all(str(user_id) in query for query in queries)
