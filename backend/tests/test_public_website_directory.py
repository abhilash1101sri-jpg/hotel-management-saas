import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from hotel_management.db.website_builder_repositories import PublicWebsiteRepository


class DirectoryMappingResult:
    def __init__(self, row: dict[str, object] | None) -> None:
        self._row = row

    def mappings(self) -> "DirectoryMappingResult":
        return self

    def first(self) -> dict[str, object] | None:
        return self._row


def test_directory_listing_returns_only_public_fields_from_a_published_site() -> None:
    tenant = SimpleNamespace(id=uuid4(), slug="harbor-house", status="active")
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=DirectoryMappingResult(
                {
                    "company_name": "Harbor House Hotels",
                    "brand_primary_color": "#285D56",
                    "brand_accent_color": "#C49A61",
                    "content": {
                        "hero_title": "A quiet stay by the water",
                        "hero_subtitle": "Independent coastal stays.",
                    },
                    "template_schema": {"layout": "boutique"},
                }
            )
        )
    )
    repository = PublicWebsiteRepository(session)

    listing = asyncio.run(repository.get_directory_listing(tenant))

    assert listing == {
        "tenant_slug": "harbor-house",
        "company_name": "Harbor House Hotels",
        "hero_title": "A quiet stay by the water",
        "hero_subtitle": "Independent coastal stays.",
        "brand_primary_color": "#285D56",
        "brand_accent_color": "#C49A61",
    }
    statement = session.execute.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "tenant_websites.status" in str(compiled)
    assert "website_versions.tenant_id" in str(compiled)


def test_directory_omits_websites_using_unsupported_template_layouts() -> None:
    tenant = SimpleNamespace(id=uuid4(), slug="unavailable-site", status="active")
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=DirectoryMappingResult(
                {
                    "company_name": "Unavailable Site",
                    "brand_primary_color": None,
                    "brand_accent_color": None,
                    "content": {"hero_title": "Unpublished layout"},
                    "template_schema": {"layout": "custom"},
                }
            )
        )
    )

    listing = asyncio.run(PublicWebsiteRepository(session).get_directory_listing(tenant))

    assert listing is None
