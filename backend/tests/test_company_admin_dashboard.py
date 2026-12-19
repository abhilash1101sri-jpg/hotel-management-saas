import asyncio
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from hotel_management.db.company_admin_repositories import CompanyAdminRepository


class MappingResult:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def mappings(self) -> list[dict[str, object]]:
        return self._rows


def repository_with_session(session: SimpleNamespace) -> CompanyAdminRepository:
    database = SimpleNamespace(
        session=session,
        context=SimpleNamespace(tenant_id=uuid4(), user_id=uuid4(), company_id=uuid4()),
    )
    return CompanyAdminRepository(database)


def test_room_type_dashboard_combines_inventory_and_allocation_metrics() -> None:
    property_id = uuid4()
    room_type_id = uuid4()
    session = SimpleNamespace(
        scalar=AsyncMock(return_value=SimpleNamespace(id=property_id)),
        execute=AsyncMock(
            side_effect=[
                MappingResult(
                    [
                        {
                            "room_type_id": room_type_id,
                            "room_type_name": "King room",
                            "total_rooms": 5,
                            "active_rooms": 4,
                            "out_of_service_rooms": 1,
                            "maintenance_rooms": 0,
                            "dirty_rooms": 1,
                            "cleaning_rooms": 1,
                        }
                    ]
                ),
                MappingResult(
                    [
                        {
                            "room_type_id": room_type_id,
                            "occupied_rooms": 2,
                            "reserved_rooms": 1,
                        }
                    ]
                ),
                MappingResult([{"room_type_id": room_type_id, "available_rooms": 1}]),
            ]
        ),
    )

    items = asyncio.run(
        repository_with_session(session).room_type_dashboard(property_id, date(2026, 12, 13))
    )

    assert items == [
        {
            "room_type_id": room_type_id,
            "room_type_name": "King room",
            "total_rooms": 5,
            "active_rooms": 4,
            "out_of_service_rooms": 1,
            "maintenance_rooms": 0,
            "dirty_rooms": 1,
            "cleaning_rooms": 1,
            "available_rooms": 1,
            "occupied_rooms": 2,
            "reserved_rooms": 1,
            "occupancy_percent": Decimal("40.00"),
        }
    ]


def test_room_type_revenue_preserves_currency_and_local_period() -> None:
    property_id = uuid4()
    room_type_id = uuid4()
    session = SimpleNamespace(
        scalar=AsyncMock(
            return_value=SimpleNamespace(id=property_id, timezone="America/New_York")
        ),
        execute=AsyncMock(
            return_value=MappingResult(
                [{"room_type_id": room_type_id, "currency": "USD", "amount": Decimal("125.50")}]
            )
        ),
    )

    result = asyncio.run(repository_with_session(session).room_type_revenue(property_id))

    assert result is not None
    assert result["through_date"] >= result["from_date"]
    assert (result["through_date"] - result["from_date"]).days == 29
    assert result["items"] == [
        {"room_type_id": room_type_id, "currency": "USD", "amount": Decimal("125.50")}
    ]
