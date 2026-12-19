from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import DATERANGE, JSONB, ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class AuditColumns:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
        onupdate=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class Tenant(Base, AuditColumns):
    __tablename__ = "tenants"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_tenants_slug"),
        CheckConstraint(
            "status IN ('active', 'suspended', 'closed')",
            name="ck_tenants_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    slug: Mapped[str] = mapped_column(String(63), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("normalized_email", name="uq_users_normalized_email"),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="ck_users_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    password_hash: Mapped[str | None] = mapped_column(String(255))
    must_change_password: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
        onupdate=func.transaction_timestamp(),
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
        Index("ix_refresh_tokens_user_family", "user_id", "family_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    family_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    current_tenant_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    replaced_by_token_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("refresh_tokens.id", ondelete="RESTRICT"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_hash"),
        Index("ix_password_reset_tokens_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(128))
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class Company(Base, AuditColumns):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_companies_tenant_id"),
        UniqueConstraint("tenant_id", "id", name="uq_companies_tenant_id_id"),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="ck_companies_status",
        ),
        CheckConstraint(
            "(brand_primary_color IS NULL OR brand_primary_color ~ '^#[0-9A-Fa-f]{6}$') "
            "AND (brand_accent_color IS NULL OR brand_accent_color ~ '^#[0-9A-Fa-f]{6}$')",
            name="ck_companies_brand_colors",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    legal_name: Mapped[str] = mapped_column(String(250), nullable=False)
    display_name: Mapped[str] = mapped_column(String(250), nullable=False)
    tax_identifier: Mapped[str | None] = mapped_column(Text)
    billing_email: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(Text)
    brand_primary_color: Mapped[str | None] = mapped_column(String(7))
    brand_accent_color: Mapped[str | None] = mapped_column(String(7))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")


class UserMembership(Base, AuditColumns):
    __tablename__ = "user_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_user_memberships_tenant_id_id"),
        UniqueConstraint("tenant_id", "user_id", name="uq_user_memberships_tenant_user"),
        ForeignKeyConstraint(
            ["tenant_id", "company_id"],
            ["companies.tenant_id", "companies.id"],
            name="fk_user_memberships_tenant_company",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('active', 'invited', 'suspended', 'removed')",
            name="ck_user_memberships_status",
        ),
        Index("ix_user_memberships_user_status", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="invited")
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invited_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class TenantOwnedColumns(AuditColumns):
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )


class Role(Base, TenantOwnedColumns):
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_roles_tenant_id_id"),
        UniqueConstraint("tenant_id", "code", name="uq_roles_tenant_code"),
        CheckConstraint(
            "scope = 'tenant' AND tenant_id IS NOT NULL",
            name="ck_roles_scope",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False, server_default="tenant")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("code", name="uq_permissions_code"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(250), nullable=False)
    module: Mapped[str] = mapped_column(Text, nullable=False, server_default="platform")


class UserRole(Base, TenantOwnedColumns):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "role_id", name="uq_user_roles_membership"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["user_memberships.tenant_id", "user_memberships.user_id"],
            name="fk_user_roles_tenant_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["roles.tenant_id", "roles.id"],
            name="fk_user_roles_tenant_role",
            ondelete="RESTRICT",
        ),
        Index("ix_user_roles_tenant_user", "tenant_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    role_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class RolePermission(Base, TenantOwnedColumns):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "role_id", "permission_id", name="uq_role_permissions"),
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["roles.tenant_id", "roles.id"],
            name="fk_role_permissions_tenant_role",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name="fk_role_permissions_permission",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    role_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    permission_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)


class Property(Base, TenantOwnedColumns):
    __tablename__ = "properties"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_properties_tenant_id_id"),
        UniqueConstraint("tenant_id", "slug", name="uq_properties_tenant_slug"),
        ForeignKeyConstraint(
            ["tenant_id", "company_id"],
            ["companies.tenant_id", "companies.id"],
            name="fk_properties_tenant_company",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('active', 'disabled', 'closed')",
            name="ck_properties_status",
        ),
        Index("ix_properties_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    slug: Mapped[str] = mapped_column(String(63), nullable=False)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    check_in_time: Mapped[time] = mapped_column(
        Time(), nullable=False, server_default=text("'15:00:00'")
    )
    check_out_time: Mapped[time] = mapped_column(
        Time(), nullable=False, server_default=text("'11:00:00'")
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default="USD")
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default="0")
    address_line1: Mapped[str | None] = mapped_column(Text)
    address_line2: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(CHAR(2))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")


class Guest(Base, TenantOwnedColumns):
    __tablename__ = "guests"
    __table_args__ = (UniqueConstraint("tenant_id", "id", name="uq_guests_tenant_id_id"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(Text)
    preferred_locale: Mapped[str | None] = mapped_column(Text)


class Booking(Base, TenantOwnedColumns):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_bookings_tenant_id_id"),
        UniqueConstraint("tenant_id", "booking_code", name="uq_bookings_tenant_code"),
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_bookings_tenant_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_bookings_tenant_guest",
            ondelete="RESTRICT",
        ),
        CheckConstraint("check_out > check_in", name="ck_bookings_dates"),
        CheckConstraint(
            "status IN ('held', 'pending', 'confirmed', 'checked_in', 'checked_out', "
            "'cancelled', 'expired', 'no_show')",
            name="ck_bookings_status",
        ),
        CheckConstraint(
            "payment_method IS NULL OR payment_method = 'offline'",
            name="ck_bookings_payment_method",
        ),
        CheckConstraint("total_amount >= 0", name="ck_bookings_total_nonnegative"),
        CheckConstraint(
            "adult_count >= 0 AND child_count >= 0",
            name="ck_bookings_guest_counts",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "property_id",
            name="uq_bookings_tenant_id_property",
        ),
        Index(
            "ix_bookings_tenant_property_checkin",
            "tenant_id",
            "property_id",
            "check_in",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="held")
    check_in: Mapped[date] = mapped_column(Date, nullable=False)
    check_out: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    adult_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    child_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default="direct")
    payment_method: Mapped[str | None] = mapped_column(String(20))
    special_requests: Mapped[str | None] = mapped_column(Text)
    public_confirmation_token_hash: Mapped[str | None] = mapped_column(String(64))


class PlatformAdminGrant(Base):
    __tablename__ = "platform_admin_grants"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_platform_admin_grants_status",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    granted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class AuditLog(Base, TenantOwnedColumns):
    __tablename__ = "audit_logs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_audit_logs_tenant_id_id"),
        Index("ix_audit_logs_tenant_occurred_at", "tenant_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    request_id: Mapped[str | None] = mapped_column(String(128))
    reason: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_subscription_plans_code_version"),
        CheckConstraint("version > 0", name="ck_subscription_plans_version"),
        CheckConstraint("price >= 0", name="ck_subscription_plans_price"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    billing_interval: Mapped[str] = mapped_column(Text, nullable=False)
    feature_limits: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class Subscription(Base, TenantOwnedColumns):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_subscriptions_tenant_id_id"),
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'cancelled', 'expired')",
            name="ck_subscriptions_status",
        ),
        CheckConstraint(
            "current_period_end > current_period_start",
            name="ck_subscriptions_period",
        ),
        Index(
            "uq_subscriptions_current_per_tenant",
            "tenant_id",
            unique=True,
            postgresql_where=text("status IN ('trialing', 'active', 'past_due')"),
        ),
        Index(
            "ix_subscriptions_tenant_status_period",
            "tenant_id",
            "status",
            "current_period_end",
        ),
        Index(
            "uq_subscriptions_external_id",
            "tenant_id",
            "external_subscription_id",
            unique=True,
            postgresql_where=text("external_subscription_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    plan_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    external_subscription_id: Mapped[str | None] = mapped_column(Text)


class RoomType(Base, TenantOwnedColumns):
    __tablename__ = "room_types"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_room_types_tenant_property",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_room_types_tenant_id_id"),
        UniqueConstraint("tenant_id", "property_id", "id", name="uq_room_types_property_id"),
        UniqueConstraint("tenant_id", "property_id", "code", name="uq_room_types_property_code"),
        CheckConstraint(
            "max_occupancy >= base_occupancy AND base_occupancy > 0",
            name="ck_room_types_occupancy",
        ),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_room_types_status"),
        Index("ix_room_types_tenant_property", "tenant_id", "property_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    max_occupancy: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    base_occupancy: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")


class Room(Base, TenantOwnedColumns):
    __tablename__ = "rooms"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.property_id", "room_types.id"],
            name="fk_rooms_tenant_property_room_type",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_rooms_tenant_id_id"),
        UniqueConstraint("tenant_id", "property_id", "id", name="uq_rooms_property_id"),
        UniqueConstraint(
            "tenant_id",
            "property_id",
            "id",
            "room_type_id",
            name="uq_rooms_property_room_type",
        ),
        UniqueConstraint(
            "tenant_id", "property_id", "room_number", name="uq_rooms_property_number"
        ),
        CheckConstraint(
            "operational_status IN ('active', 'out_of_service', 'maintenance', 'retired')",
            name="ck_rooms_operational_status",
        ),
        CheckConstraint(
            "housekeeping_status IN ('ready', 'dirty', 'cleaning')",
            name="ck_rooms_housekeeping_status",
        ),
        Index(
            "ix_rooms_tenant_property_status",
            "tenant_id",
            "property_id",
            "operational_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_type_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_number: Mapped[str] = mapped_column(Text, nullable=False)
    floor_label: Mapped[str | None] = mapped_column(Text)
    operational_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")
    housekeeping_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="ready")


class Facility(Base, TenantOwnedColumns):
    __tablename__ = "facilities"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_facilities_tenant_id_id"),
        UniqueConstraint("tenant_id", "code", name="uq_facilities_tenant_code"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class PropertyFacility(Base):
    __tablename__ = "property_facilities"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_property_facilities_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "facility_id"],
            ["facilities.tenant_id", "facilities.id"],
            name="fk_property_facilities_facility",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    facility_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class RoomRatePlan(Base, TenantOwnedColumns):
    __tablename__ = "room_rate_plans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.id"],
            name="fk_room_rate_plans_room_type",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_room_rate_plans_tenant_id_id"),
        UniqueConstraint("tenant_id", "room_type_id", "code", name="uq_room_rate_plans_code"),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_room_rate_plans_status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    room_type_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    refundable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")


class RoomRateCalendar(Base, TenantOwnedColumns):
    __tablename__ = "room_rate_calendar"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "room_rate_plan_id"],
            ["room_rate_plans.tenant_id", "room_rate_plans.id"],
            name="fk_room_rate_calendar_plan",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "room_rate_plan_id",
            "stay_date",
            name="uq_room_rate_calendar_plan_date",
        ),
        CheckConstraint("amount >= 0", name="ck_room_rate_calendar_amount"),
        CheckConstraint(
            "minimum_stay IS NULL OR minimum_stay > 0",
            name="ck_room_rate_calendar_minimum_stay",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    room_rate_plan_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    stay_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    minimum_stay: Mapped[int | None] = mapped_column(SmallInteger)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class BookingPromotion(Base, TenantOwnedColumns):
    __tablename__ = "booking_promotions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_booking_promotions_property",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "property_id", "code", name="uq_booking_promotions_code"),
        CheckConstraint(
            "discount_type IN ('percentage', 'fixed')",
            name="ck_booking_promotions_discount_type",
        ),
        CheckConstraint(
            "(discount_type = 'percentage' AND discount_value > 0 AND discount_value <= 100) "
            "OR (discount_type = 'fixed' AND discount_value > 0)",
            name="ck_booking_promotions_discount_value",
        ),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="ck_booking_promotions_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(20), nullable=False)
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")


class BookingIdempotencyKey(Base):
    __tablename__ = "booking_idempotency_keys"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_booking_idempotency_booking",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "operation", "idempotency_key", name="uq_booking_idempotency_key"
        ),
        CheckConstraint(
            "operation IN ('create', 'offline_payment')",
            name="ck_booking_idempotency_operation",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    operation: Mapped[str] = mapped_column(String(30), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class BookingRoom(Base, TenantOwnedColumns):
    __tablename__ = "booking_rooms"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_id", "property_id"],
            ["bookings.tenant_id", "bookings.id", "bookings.property_id"],
            name="fk_booking_rooms_booking_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.property_id", "room_types.id"],
            name="fk_booking_rooms_property_room_type",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_booking_rooms_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "id",
            "property_id",
            "room_type_id",
            name="uq_booking_rooms_allocation_target",
        ),
        UniqueConstraint("tenant_id", "booking_id", "line_number", name="uq_booking_rooms_line"),
        CheckConstraint(
            "line_number > 0 AND adults >= 0 AND children >= 0",
            name="ck_booking_rooms_guest_counts",
        ),
        CheckConstraint(
            "room_amount >= 0 AND tax_amount >= 0 AND discount_amount >= 0",
            name="ck_booking_rooms_amounts",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    booking_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_type_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    adults: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    children: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    room_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default="0"
    )
    rate_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class RoomAllocation(Base):
    __tablename__ = "room_allocations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_room_id", "property_id", "room_type_id"],
            [
                "booking_rooms.tenant_id",
                "booking_rooms.id",
                "booking_rooms.property_id",
                "booking_rooms.room_type_id",
            ],
            name="fk_room_allocations_booking_room",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id", "room_type_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id", "rooms.room_type_id"],
            name="fk_room_allocations_room",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_room_allocations_tenant_id_id"),
        CheckConstraint("check_out > check_in", name="ck_room_allocations_dates"),
        CheckConstraint(
            "status IN ('held', 'confirmed', 'checked_in', 'released', 'expired')",
            name="ck_room_allocations_status",
        ),
        CheckConstraint(
            "status != 'held' OR hold_expires_at IS NOT NULL",
            name="ck_room_allocations_hold_expiry",
        ),
        Index(
            "uq_room_allocations_active_booking_room",
            "tenant_id",
            "booking_room_id",
            unique=True,
            postgresql_where=text("status IN ('held', 'confirmed', 'checked_in')"),
        ),
        Index(
            "ix_room_allocations_tenant_booking_room",
            "tenant_id",
            "booking_room_id",
        ),
        ExcludeConstraint(
            ("tenant_id", "="),
            ("room_id", "="),
            ("stay", "&&"),
            name="ex_room_allocations_no_overlap",
            using="gist",
            where=text("status IN ('held', 'confirmed', 'checked_in')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    booking_room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_type_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    check_in: Mapped[date] = mapped_column(Date, nullable=False)
    check_out: Mapped[date] = mapped_column(Date, nullable=False)
    stay: Mapped[Any] = mapped_column(
        DATERANGE,
        Computed("daterange(check_in, check_out, '[)')", persisted=True),
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class TenantEventColumns:
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )


class BookingStatusHistory(Base, TenantEventColumns):
    __tablename__ = "booking_status_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_booking_status_history_booking",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "booking_id",
            "sequence_no",
            name="uq_booking_status_history_sequence",
        ),
        Index(
            "ix_booking_status_history_sequence",
            "tenant_id",
            "booking_id",
            "sequence_no",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    booking_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(nullable=False)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class CheckinRecord(Base, TenantEventColumns):
    __tablename__ = "checkin_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_checkin_records_booking_room",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_checkin_records_guest",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    booking_room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    guest_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class CheckoutRecord(Base, TenantEventColumns):
    __tablename__ = "checkout_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_checkout_records_booking_room",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    booking_room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    checked_out_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class GuestCharge(Base, TenantEventColumns):
    __tablename__ = "guest_charges"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_guest_charges_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_guest_charges_guest",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_guest_charges_booking",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_guest_charges_tenant_id_id"),
        Index(
            "uq_guest_charges_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_guest_charges_booking_time", "tenant_id", "booking_id", "occurred_at"),
        CheckConstraint(
            "quantity > 0 AND unit_amount >= 0 AND tax_amount >= 0",
            name="ck_guest_charges_amounts",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    charge_code: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    unit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_rate_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="0"
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class HousekeepingTask(Base, TenantOwnedColumns):
    __tablename__ = "housekeeping_tasks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_housekeeping_tasks_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_housekeeping_tasks_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id"],
            name="fk_housekeeping_tasks_room",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_housekeeping_tasks_booking",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assigned_to_user_id"],
            ["user_memberships.tenant_id", "user_memberships.user_id"],
            name="fk_housekeeping_tasks_assignee",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('open', 'assigned', 'in_progress', 'completed', 'cancelled')",
            name="ck_housekeeping_tasks_status",
        ),
        CheckConstraint(
            "priority IN ('normal', 'high', 'urgent')",
            name="ck_housekeeping_tasks_priority",
        ),
        Index(
            "ix_housekeeping_tasks_property_status",
            "tenant_id",
            "property_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="open")
    priority: Mapped[str] = mapped_column(Text, nullable=False, server_default="normal")
    instructions: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MaintenanceWorkOrder(Base, TenantOwnedColumns):
    __tablename__ = "maintenance_work_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_maintenance_work_orders_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_maintenance_work_orders_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id"],
            name="fk_maintenance_work_orders_room",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assigned_to_user_id"],
            ["user_memberships.tenant_id", "user_memberships.user_id"],
            name="fk_maintenance_work_orders_assignee",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('open', 'assigned', 'in_progress', 'on_hold', 'completed', 'cancelled')",
            name="ck_maintenance_work_orders_status",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_maintenance_work_orders_priority",
        ),
        Index(
            "ix_maintenance_work_orders_property_status",
            "tenant_id",
            "property_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    room_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    took_room_out_of_service: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="open")
    priority: Mapped[str] = mapped_column(Text, nullable=False, server_default="normal")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Invoice(Base, TenantOwnedColumns):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_invoices_tenant_id_id"),
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_number"),
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_invoices_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_invoices_guest",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_invoices_booking",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "subtotal >= 0 AND tax_total >= 0 AND total >= 0",
            name="ck_invoices_amounts",
        ),
        Index("ix_invoices_guest_issued", "tenant_id", "guest_id", "issued_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    invoice_number: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class Payment(Base, TenantEventColumns):
    __tablename__ = "payments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_payments_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_payments_guest",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_payments_booking",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_payments_invoice",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_payments_tenant_id_id"),
        Index(
            "uq_payments_provider_reference",
            "tenant_id",
            "provider",
            "provider_reference",
            unique=True,
            postgresql_where=text("provider_reference IS NOT NULL"),
        ),
        Index(
            "uq_payments_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_payments_booking_created", "tenant_id", "booking_id", "created_at"),
        CheckConstraint("amount > 0", name="ck_payments_amount"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    invoice_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class Refund(Base, TenantEventColumns):
    __tablename__ = "refunds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_refunds_payment",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_refunds_tenant_id_id"),
        Index(
            "uq_refunds_provider_reference",
            "tenant_id",
            "provider",
            "provider_reference",
            unique=True,
            postgresql_where=text("provider_reference IS NOT NULL"),
        ),
        Index("ix_refunds_payment_created", "tenant_id", "payment_id", "created_at"),
        Index(
            "uq_refunds_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint("amount > 0", name="ck_refunds_amount"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    payment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class InvoiceItem(Base, TenantEventColumns):
    __tablename__ = "invoice_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_invoice_items_invoice",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_charge_id"],
            ["guest_charges.tenant_id", "guest_charges.id"],
            name="fk_invoice_items_guest_charge",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_ledger_entry_id"],
            ["guest_ledger_entries.tenant_id", "guest_ledger_entries.id"],
            name="fk_invoice_items_guest_ledger_entry",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_invoice_items_tenant_id_id"),
        UniqueConstraint("tenant_id", "invoice_id", "line_number", name="uq_invoice_items_line"),
        UniqueConstraint(
            "tenant_id", "guest_ledger_entry_id", name="uq_invoice_items_guest_ledger_entry"
        ),
        Index("ix_invoice_items_invoice", "tenant_id", "invoice_id"),
        Index(
            "ix_invoice_items_entry_type",
            "tenant_id",
            "entry_type",
            "guest_ledger_entry_id",
        ),
        CheckConstraint(
            "line_number > 0 AND quantity > 0 AND unit_amount >= 0 AND tax_amount >= 0",
            name="ck_invoice_items_amounts",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    invoice_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_charge_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    guest_ledger_entry_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    entry_type: Mapped[str | None] = mapped_column(String(30))
    is_credit: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    line_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    unit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class ExpenseCategory(Base, TenantOwnedColumns):
    __tablename__ = "expense_categories"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_expense_categories_tenant_id_id"),
        UniqueConstraint("tenant_id", "code", name="uq_expense_categories_code"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Expense(Base, TenantOwnedColumns):
    __tablename__ = "expenses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_expenses_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "category_id"],
            ["expense_categories.tenant_id", "expense_categories.id"],
            name="fk_expenses_category",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reversal_of_expense_id"],
            ["expenses.tenant_id", "expenses.id"],
            name="fk_expenses_reversal",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_expenses_tenant_id_id"),
        Index("ix_expenses_property_date", "tenant_id", "property_id", "expense_date"),
        Index("ix_expenses_category_date", "tenant_id", "category_id", "expense_date"),
        Index(
            "uq_expenses_reversal",
            "tenant_id",
            "reversal_of_expense_id",
            unique=True,
            postgresql_where=text("reversal_of_expense_id IS NOT NULL"),
        ),
        Index(
            "uq_expenses_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint("amount >= 0", name="ck_expenses_amount"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    vendor_name: Mapped[str | None] = mapped_column(Text)
    reference: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    reversal_of_expense_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))


class GuestLedgerEntry(Base, TenantEventColumns):
    __tablename__ = "guest_ledger_entries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_guest_ledger_entries_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_guest_ledger_entries_guest",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_guest_ledger_entries_booking",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_guest_ledger_entries_booking_room",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "guest_charge_id"],
            ["guest_charges.tenant_id", "guest_charges.id"],
            name="fk_guest_ledger_entries_charge",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_guest_ledger_entries_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "refund_id"],
            ["refunds.tenant_id", "refunds.id"],
            name="fk_guest_ledger_entries_refund",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reversal_of_entry_id"],
            ["guest_ledger_entries.tenant_id", "guest_ledger_entries.id"],
            name="fk_guest_ledger_entries_reversal",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_guest_ledger_entries_tenant_id_id"),
        Index(
            "ix_guest_ledger_entries_guest_time",
            "tenant_id",
            "guest_id",
            "currency",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_guest_ledger_entries_property_time",
            "tenant_id",
            "property_id",
            "currency",
            "occurred_at",
        ),
        Index(
            "uq_guest_ledger_entries_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        *(
            Index(
                f"uq_guest_ledger_entries_{source_column}_type",
                "tenant_id",
                source_column,
                "entry_type",
                unique=True,
                postgresql_where=text(f"{source_column} IS NOT NULL"),
            )
            for source_column in ("booking_room_id", "guest_charge_id", "payment_id", "refund_id")
        ),
        Index(
            "uq_guest_ledger_entries_reversal",
            "tenant_id",
            "reversal_of_entry_id",
            unique=True,
            postgresql_where=text("reversal_of_entry_id IS NOT NULL"),
        ),
        CheckConstraint("amount > 0", name="ck_guest_ledger_entries_amount"),
        CheckConstraint(
            "entry_type IN ('room_charge', 'service_charge', 'tax', 'tax_credit', 'discount', "
            "'payment', 'payment_refund', 'debit_adjustment', 'credit_adjustment')",
            name="ck_guest_ledger_entries_type",
        ),
        CheckConstraint(
            "(entry_type IN ('room_charge', 'service_charge', 'tax', 'payment_refund', "
            "'debit_adjustment') AND side = 'debit') OR "
            "(entry_type IN ('tax_credit', 'discount', 'payment', 'credit_adjustment') "
            "AND side = 'credit')",
            name="ck_guest_ledger_entries_side",
        ),
        CheckConstraint(
            "num_nonnulls(booking_room_id, guest_charge_id, payment_id, refund_id) <= 1",
            name="ck_guest_ledger_entries_single_source",
        ),
        CheckConstraint(
            "(booking_room_id IS NOT NULL OR guest_charge_id IS NOT NULL "
            "OR payment_id IS NOT NULL OR refund_id IS NOT NULL) "
            "OR (entry_type IN ('discount', 'tax_credit', 'debit_adjustment', 'credit_adjustment') "
            "AND reason IS NOT NULL)",
            name="ck_guest_ledger_entries_source",
        ),
        CheckConstraint(
            "tax_rate_snapshot IS NULL OR (tax_rate_snapshot >= 0 AND tax_rate_snapshot <= 100)",
            name="ck_guest_ledger_entries_tax_rate",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    guest_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    booking_room_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    guest_charge_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    payment_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    refund_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    entry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    tax_rate_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))
    reversal_of_entry_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.transaction_timestamp()
    )
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.transaction_timestamp()
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class PaymentWebhookEvent(Base, TenantEventColumns):
    __tablename__ = "payment_webhook_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_payment_webhook_events_payment",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "provider", "provider_event_id", name="uq_payment_webhook_events_provider_event"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_payment_webhook_events_tenant_id_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    payment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.transaction_timestamp()
    )


class WebsiteTemplate(Base):
    __tablename__ = "website_templates"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_website_templates_code_version"),
        CheckConstraint("version > 0", name="ck_website_templates_version"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    template_schema: Mapped[dict[str, Any]] = mapped_column("schema", JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class TenantWebsite(Base, TenantOwnedColumns):
    __tablename__ = "tenant_websites"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_tenant_websites_tenant_id_id"),
        UniqueConstraint("tenant_id", name="uq_tenant_websites_tenant_id"),
        UniqueConstraint("tenant_id", "domain", name="uq_tenant_websites_domain"),
        CheckConstraint(
            "status IN ('draft', 'published', 'disabled')",
            name="ck_tenant_websites_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "id", "draft_version_id"],
            ["website_versions.tenant_id", "website_versions.website_id", "website_versions.id"],
            name="fk_tenant_websites_draft_version",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "id", "published_version_id"],
            ["website_versions.tenant_id", "website_versions.website_id", "website_versions.id"],
            name="fk_tenant_websites_published_version",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    template_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("website_templates.id", ondelete="RESTRICT"),
        nullable=False,
    )
    domain: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="draft")
    draft_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    published_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))


class WebsiteVersion(Base):
    __tablename__ = "website_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_versions_website",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "website_id",
            "id",
            name="uq_website_versions_website_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            name="uq_website_versions_tenant_id_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "website_id",
            "version_number",
            name="uq_website_versions_number",
        ),
        CheckConstraint(
            "version_number > 0 AND status IN ('draft', 'published', 'archived')",
            name="ck_website_versions_status",
        ),
        Index(
            "ix_website_versions_status_version",
            "tenant_id",
            "website_id",
            "status",
            "version_number",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    website_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class WebsiteMedia(Base, TenantEventColumns):
    __tablename__ = "website_media"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "website_version_id"],
            ["website_versions.tenant_id", "website_versions.id"],
            name="fk_website_media_version",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "website_version_id",
            "blob_key",
            name="uq_website_media_blob_key",
        ),
        Index("ix_website_media_version", "tenant_id", "website_version_id"),
        CheckConstraint("byte_length >= 0", name="ck_website_media_byte_length"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    website_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    blob_key: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(Text)
    byte_length: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class WebsiteAsset(Base, TenantEventColumns):
    __tablename__ = "website_assets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_assets_website",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "website_id", "id", name="uq_website_assets_website_id"),
        CheckConstraint(
            "kind IN ('logo', 'banner', 'gallery')",
            name="ck_website_assets_kind",
        ),
        Index("ix_website_assets_website", "tenant_id", "website_id"),
        CheckConstraint("byte_length > 0", name="ck_website_assets_byte_length"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    website_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    blob_key: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    byte_length: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
    )


class WebsiteContactSubmission(Base):
    __tablename__ = "website_contact_submissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_contact_submissions_website",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_website_contact_submissions_website_submitted",
            "tenant_id",
            "website_id",
            "submitted_at",
        ),
        CheckConstraint("length(sender_name) > 0", name="ck_website_contact_sender_name"),
        CheckConstraint("length(message) > 0", name="ck_website_contact_message"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    website_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    sender_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sender_email: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )


class ReportJob(Base, TenantOwnedColumns):
    __tablename__ = "report_jobs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_report_jobs_tenant_id_id"),
        Index("ix_report_jobs_queue", "tenant_id", "status", "created_at"),
        Index("ix_report_jobs_expiry", "tenant_id", "status", "expires_at"),
        CheckConstraint(
            "report_type IN ('bookings_daily', 'bookings_monthly', 'occupancy', 'arrivals', "
            "'departures', 'revenue', 'guest_balances', 'expenses', 'payments', "
            "'property_comparison')",
            name="ck_report_jobs_report_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed', 'expired')",
            name="ck_report_jobs_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    requester_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    blob_key: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationOutbox(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_notification_outbox_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_notification_outbox_booking",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_notification_outbox_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "refund_id"],
            ["refunds.tenant_id", "refunds.id"],
            name="fk_notification_outbox_refund",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_notification_outbox_tenant_id_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_notification_outbox_idempotency"),
        Index("ix_notification_outbox_queue", "tenant_id", "status", "available_at"),
        CheckConstraint(
            "event_type IN ('booking_confirmation', 'booking_cancellation', 'payment_receipt', "
            "'refund_confirmation', 'arrival_reminder')",
            name="ck_notification_outbox_event_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'sent', 'failed')",
            name="ck_notification_outbox_status",
        ),
        CheckConstraint(
            "num_nonnulls(booking_id, payment_id, refund_id) = 1",
            name="ck_notification_outbox_single_source",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="ck_notification_outbox_attempts",
        ),
        CheckConstraint(
            "(event_type IN ('booking_confirmation', 'booking_cancellation', 'arrival_reminder') "
            "AND booking_id IS NOT NULL AND payment_id IS NULL AND refund_id IS NULL) "
            "OR (event_type = 'payment_receipt' AND booking_id IS NULL "
            "AND payment_id IS NOT NULL AND refund_id IS NULL) "
            "OR (event_type = 'refund_confirmation' AND booking_id IS NULL "
            "AND payment_id IS NULL AND refund_id IS NOT NULL)",
            name="ck_notification_outbox_event_source",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    property_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    payment_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    refund_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.transaction_timestamp(),
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
