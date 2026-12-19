import pytest
from pydantic import ValidationError

from hotel_management.api.front_desk_schemas import (
    StaffHousekeepingStatusRequest,
    StaffMaintenanceStatusRequest,
)


@pytest.mark.parametrize(
    "schema",
    [StaffHousekeepingStatusRequest, StaffMaintenanceStatusRequest],
)
def test_staff_status_update_requires_a_nonblank_comment(schema) -> None:
    with pytest.raises(ValidationError, match="A comment is required"):
        schema(status="in_progress", comment="   ")


def test_staff_status_update_trims_the_persisted_comment() -> None:
    request = StaffHousekeepingStatusRequest(
        status="in_progress",
        comment="  Room inspection started.  ",
    )

    assert request.comment == "Room inspection started."
