import asyncio
from types import SimpleNamespace
from uuid import UUID

from hotel_management.db.models import Property, WebsiteAsset
from hotel_management.db.website_builder_repositories import WebsiteBuilderRepository


def test_editor_lists_active_templates_with_supported_layouts_regardless_of_code() -> None:
    templates = [
        SimpleNamespace(
            id="classic-id",
            code="classic-hotel",
            version=1,
            name="Classic Hotel",
            is_active=True,
            template_schema={"layout": "classic"},
        ),
        SimpleNamespace(
            id="boutique-id",
            code="boutique-retreat",
            version=1,
            name="Boutique Retreat",
            is_active=True,
            template_schema={"layout": "boutique"},
        ),
        SimpleNamespace(
            id="resort-id",
            code="luxury-resort",
            version=1,
            name="Luxury Resort",
            is_active=True,
            template_schema={"layout": "resort"},
        ),
        SimpleNamespace(
            id="inactive-id",
            code="old-template",
            version=1,
            name="Old Template",
            is_active=False,
            template_schema={"layout": "modern"},
        ),
        SimpleNamespace(
            id="unsupported-id",
            code="unsupported-template",
            version=1,
            name="Unsupported Template",
            is_active=True,
            template_schema={"layout": "custom"},
        ),
    ]

    class FakeSession:
        async def scalars(self, _statement: object) -> list[SimpleNamespace]:
            return templates

    repository = object.__new__(WebsiteBuilderRepository)
    repository._session = FakeSession()

    result = asyncio.run(repository.get_supported_templates())

    assert [template.code for template in result] == [
        "classic-hotel",
        "boutique-retreat",
        "luxury-resort",
    ]


def test_featured_images_must_belong_to_current_tenant_and_property() -> None:
    tenant_id = UUID("c77f7b19-bb89-4fd8-8185-7e442e1a195b")
    tenant_property_id = UUID("a22f7b19-bb89-4fd8-8185-7e442e1a195b")
    other_property_id = UUID("b22f7b19-bb89-4fd8-8185-7e442e1a195b")
    room_type_id = UUID("d22f7b19-bb89-4fd8-8185-7e442e1a195b")
    asset_id = UUID("e22f7b19-bb89-4fd8-8185-7e442e1a195b")

    class FakeSession:
        async def scalars(self, statement: object) -> list[object]:
            entity = statement.column_descriptions[0]["entity"]
            if entity is Property:
                return [tenant_property_id]
            if entity is WebsiteAsset:
                return [SimpleNamespace(id=asset_id, kind="gallery")]
            return []

        async def execute(self, _statement: object) -> list[tuple[UUID, UUID]]:
            return [(other_property_id, room_type_id)]

    repository = object.__new__(WebsiteBuilderRepository)
    repository._session = FakeSession()
    repository._tenant_id = tenant_id
    website = SimpleNamespace(id=UUID("f22f7b19-bb89-4fd8-8185-7e442e1a195b"))

    property_photo_valid = asyncio.run(
        repository.validate_asset_references(
            website,
            {
                "property_images": [
                    {"property_id": str(other_property_id), "asset_id": str(asset_id)}
                ]
            },
        )
    )
    room_photo_valid = asyncio.run(
        repository.validate_asset_references(
            website,
            {
                "room_images": [
                    {
                        "property_id": str(tenant_property_id),
                        "room_type_id": str(room_type_id),
                        "asset_id": str(asset_id),
                    }
                ]
            },
        )
    )

    assert not property_photo_valid
    assert not room_photo_valid
