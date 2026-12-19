import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from hotel_management.core.security import verify_password
from hotel_management.db.models import AuditLog, Role, User, UserMembership, UserRole
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.tenant_admin import (
    StaffAccountAlreadyExists,
    create_tenant_staff_account,
)


def test_staff_account_service_hashes_password_and_creates_tenant_staff_membership() -> None:
    tenant_id, company_id, actor_id = uuid4(), uuid4(), uuid4()
    staff_role = Role(
        id=uuid4(),
        tenant_id=tenant_id,
        code="tenant_staff",
        name="Tenant Staff",
        is_system=True,
    )
    added: list[object] = []
    session = SimpleNamespace()
    session.scalar = AsyncMock(side_effect=[None, staff_role])
    session.add = Mock(side_effect=added.append)

    async def flush() -> None:
        for item in added:
            if isinstance(item, (User, UserMembership)) and item.id is None:
                item.id = uuid4()

    session.flush = AsyncMock(side_effect=flush)

    @asynccontextmanager
    async def begin_nested():
        yield

    session.begin_nested = begin_nested
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=actor_id,
            tenant_id=tenant_id,
            company_id=company_id,
        ),
    )
    password = "temporary-password-123"

    member = asyncio.run(
        create_tenant_staff_account(
            database,
            display_name="Hotel Staff",
            email="staff@example.test",
            temporary_password=password,
            request_id="request-1",
        )
    )

    user = next(item for item in added if isinstance(item, User))
    membership = next(item for item in added if isinstance(item, UserMembership))
    user_role = next(item for item in added if isinstance(item, UserRole))
    audit_log = next(item for item in added if isinstance(item, AuditLog))
    assert user.password_hash is not None
    assert user.password_hash != password
    assert verify_password(password, user.password_hash)
    assert user.must_change_password is True
    assert user.email_verified_at is None
    assert membership.user_id == user.id == member.user_id
    assert membership.tenant_id == tenant_id
    assert membership.company_id == company_id
    assert user_role.role_id == staff_role.id
    assert audit_log.action == "tenant.staff_account_created"
    assert audit_log.actor_user_id == actor_id


def test_staff_account_service_rejects_an_existing_global_email() -> None:
    session = SimpleNamespace(
        scalar=AsyncMock(return_value=uuid4()),
        add=Mock(),
        flush=AsyncMock(),
    )
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=uuid4(),
            tenant_id=uuid4(),
            company_id=uuid4(),
        ),
    )

    with pytest.raises(StaffAccountAlreadyExists):
        asyncio.run(
            create_tenant_staff_account(
                database,
                display_name="Hotel Staff",
                email="staff@example.test",
                temporary_password="temporary-password-123",
                request_id=None,
            )
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()
