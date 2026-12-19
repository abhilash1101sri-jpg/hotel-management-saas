import pytest
from pydantic import ValidationError

from hotel_management.api.super_admin_company_schemas import CompanyStatusUpdateRequest
from hotel_management.api.tenant_admin_schemas import (
    AddTenantMemberRequest,
    CreateTenantStaffAccountRequest,
    ProvisionTenantRequest,
)


def test_tenant_provisioning_normalizes_slug_names_and_owner_email() -> None:
    request = ProvisionTenantRequest(
        tenantSlug="  North-Star ",
        legalName=" North Star Hospitality Ltd ",
        displayName=" North Star ",
        ownerEmail=" Owner@Example.Test ",
        ownerDisplayName=" Owner One ",
        temporaryPassword="temporary-password-1",
    )

    assert request.tenant_slug == "north-star"
    assert request.legal_name == "North Star Hospitality Ltd"
    assert request.display_name == "North Star"
    assert request.owner_email == "owner@example.test"
    assert request.owner_display_name == "Owner One"
    assert request.temporary_password.get_secret_value() == "temporary-password-1"
    assert "temporary-password-1" not in repr(request)


@pytest.mark.parametrize("slug", ["a", "-north", "north-", "north star", "hôtel"])
def test_tenant_provisioning_rejects_invalid_slugs(slug: str) -> None:
    with pytest.raises(ValidationError):
        ProvisionTenantRequest(
            tenantSlug=slug,
            legalName="North Star Hospitality Ltd",
            displayName="North Star",
            ownerEmail="owner@example.test",
            ownerDisplayName="Owner One",
            temporaryPassword="temporary-password-1",
        )


def test_tenant_provisioning_requires_a_nonblank_owner_and_long_temporary_password() -> None:
    with pytest.raises(ValidationError):
        ProvisionTenantRequest(
            tenantSlug="north-star",
            legalName="North Star Hospitality Ltd",
            displayName="North Star",
            ownerEmail="owner@example.test",
            ownerDisplayName=" ",
            temporaryPassword="short",
        )


def test_membership_request_normalizes_email_and_rejects_invalid_email() -> None:
    request = AddTenantMemberRequest(email=" Staff@Example.Test ")

    assert request.email == "staff@example.test"
    with pytest.raises(ValidationError):
        AddTenantMemberRequest(email="staff@example.test\r\nBcc:attacker@example.test")


def test_staff_account_request_normalizes_fields_and_hides_temporary_password() -> None:
    request = CreateTenantStaffAccountRequest(
        displayName=" Hotel Staff ",
        email=" Staff@Example.Test ",
        temporaryPassword="temporary-password-1",
    )

    assert request.display_name == "Hotel Staff"
    assert request.email == "staff@example.test"
    assert request.temporary_password.get_secret_value() == "temporary-password-1"
    assert "temporary-password-1" not in repr(request)


def test_staff_account_request_rejects_blank_names_and_short_passwords() -> None:
    with pytest.raises(ValidationError):
        CreateTenantStaffAccountRequest(
            displayName=" ",
            email="staff@example.test",
            temporaryPassword="temporary-password-1",
        )
    with pytest.raises(ValidationError):
        CreateTenantStaffAccountRequest(
            displayName="Hotel Staff",
            email="staff@example.test",
            temporaryPassword="short",
        )


@pytest.mark.parametrize("status", ["active", "suspended"])
def test_company_status_request_accepts_only_supported_lifecycle_states(status: str) -> None:
    assert CompanyStatusUpdateRequest(status=status).status == status


def test_company_status_request_rejects_closed_state() -> None:
    with pytest.raises(ValidationError):
        CompanyStatusUpdateRequest(status="closed")
