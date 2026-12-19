import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from hotel_management.db.models import AuditLog, Role, User, UserRole
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.tenant_admin import (
    _OPERATIONAL_ROLE_DEFINITIONS,
    TenantOwnerRoleProtected,
    assign_tenant_member_role,
)


def _database(
    *,
    actor_id,
    tenant_id,
    session,
) -> TenantDatabase:
    return TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=actor_id,
            tenant_id=tenant_id,
            company_id=uuid4(),
        ),
    )


def test_assign_tenant_role_replaces_previous_role_and_audits_change() -> None:
    actor_id, tenant_id, user_id = uuid4(), uuid4(), uuid4()
    membership_id, old_role_id, new_role_id = uuid4(), uuid4(), uuid4()
    membership = SimpleNamespace(id=membership_id, status="active")
    user = User(id=user_id, normalized_email="staff@example.test", display_name="Staff")
    role = Role(
        id=new_role_id,
        tenant_id=tenant_id,
        code="housekeeping_staff",
        name="Housekeeping Staff",
        is_system=True,
    )
    added: list[object] = []
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[membership, user, role]),
        execute=AsyncMock(side_effect=[[(old_role_id, "tenant_staff")], None]),
        add=Mock(side_effect=added.append),
        flush=AsyncMock(),
    )

    @asynccontextmanager
    async def begin_nested():
        yield

    session.begin_nested = begin_nested
    member = asyncio.run(
        assign_tenant_member_role(
            _database(actor_id=actor_id, tenant_id=tenant_id, session=session),
            user_id=user_id,
            role_code="housekeeping_staff",
            request_id="request-1",
        )
    )

    user_role = next(item for item in added if isinstance(item, UserRole))
    audit_log = next(item for item in added if isinstance(item, AuditLog))
    assert member.role_code == "housekeeping_staff"
    assert user_role.tenant_id == tenant_id
    assert user_role.user_id == user_id
    assert user_role.role_id == new_role_id
    assert audit_log.action == "tenant.member_role_changed"
    assert audit_log.details == {
        "user_id": str(user_id),
        "old_role_codes": ["tenant_staff"],
        "new_role_code": "housekeeping_staff",
    }


def test_tenant_owner_role_cannot_be_changed() -> None:
    actor_id, tenant_id, user_id = uuid4(), uuid4(), uuid4()
    membership = SimpleNamespace(id=uuid4(), status="active")
    user = User(id=user_id, normalized_email="owner@example.test", display_name="Owner")
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[membership, user]),
        execute=AsyncMock(return_value=[(uuid4(), "tenant_owner")]),
    )

    with pytest.raises(TenantOwnerRoleProtected):
        asyncio.run(
            assign_tenant_member_role(
                _database(actor_id=actor_id, tenant_id=tenant_id, session=session),
                user_id=user_id,
                role_code="tenant_staff",
                request_id=None,
            )
        )

    assert session.scalar.await_count == 2


@pytest.mark.parametrize("role_code", ["housekeeping_manager", "maintenance_manager"])
def test_operational_managers_can_select_tenant_properties(role_code: str) -> None:
    _, permissions = _OPERATIONAL_ROLE_DEFINITIONS[role_code]

    assert "properties.read" in permissions
