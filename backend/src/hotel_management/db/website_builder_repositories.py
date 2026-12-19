from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import String, and_, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import (
    AuditLog,
    Company,
    Facility,
    Property,
    PropertyFacility,
    Room,
    RoomType,
    Tenant,
    TenantWebsite,
    WebsiteAsset,
    WebsiteContactSubmission,
    WebsiteTemplate,
    WebsiteVersion,
)
from hotel_management.db.tenant import TenantDatabase

SUPPORTED_TEMPLATE_LAYOUTS = frozenset({"classic", "modern", "boutique", "resort"})


def _supports_template_layout(template: WebsiteTemplate) -> bool:
    schema = template.template_schema
    return (
        isinstance(schema, dict)
        and isinstance(schema.get("layout"), str)
        and schema["layout"] in SUPPORTED_TEMPLATE_LAYOUTS
    )


class WebsiteBuilderRepository:
    def __init__(self, database: TenantDatabase) -> None:
        self._database = database
        self._session = database.session
        self._tenant_id = database.context.tenant_id
        self._user_id = database.context.user_id

    def _audit(self, action: str, entity_id: UUID) -> None:
        self._session.add(
            AuditLog(
                tenant_id=self._tenant_id,
                actor_user_id=self._user_id,
                action=action,
                entity_type="tenant_website",
                entity_id=entity_id,
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
        )

    async def get_supported_templates(self) -> list[WebsiteTemplate]:
        result = await self._session.scalars(
            select(WebsiteTemplate)
            .where(WebsiteTemplate.is_active.is_(True))
            .order_by(WebsiteTemplate.code, WebsiteTemplate.version.desc())
        )
        return [
            template
            for template in result
            if template.is_active and _supports_template_layout(template)
        ]

    async def get_template(
        self, template_id: UUID, *, active_only: bool = True
    ) -> WebsiteTemplate | None:
        conditions = [WebsiteTemplate.id == template_id]
        if active_only:
            conditions.append(WebsiteTemplate.is_active.is_(True))
        template = await self._session.scalar(select(WebsiteTemplate).where(*conditions))
        return template if template is not None and _supports_template_layout(template) else None

    async def get_website(self) -> TenantWebsite | None:
        return await self._session.scalar(
            select(TenantWebsite).where(TenantWebsite.tenant_id == self._tenant_id)
        )

    async def get_website_for_update(self) -> TenantWebsite | None:
        return await self._session.scalar(
            select(TenantWebsite)
            .where(TenantWebsite.tenant_id == self._tenant_id)
            .with_for_update()
        )

    async def get_company(self) -> Company | None:
        company_id = self._database.context.company_id
        if company_id is None:
            return None
        return await self._session.scalar(
            select(Company).where(
                Company.tenant_id == self._tenant_id,
                Company.id == company_id,
            )
        )

    async def get_preview_data(
        self,
    ) -> tuple[Company | None, Tenant | None, list[dict[str, Any]]]:
        company = await self.get_company()
        tenant = await self._session.scalar(select(Tenant).where(Tenant.id == self._tenant_id))
        properties = await PublicWebsiteRepository(self._session).list_properties(self._tenant_id)
        return company, tenant, properties

    async def get_editor_data(
        self,
    ) -> tuple[
        list[WebsiteTemplate],
        TenantWebsite | None,
        WebsiteVersion | None,
        list[WebsiteVersion],
        list[WebsiteAsset],
    ]:
        templates = await self.get_supported_templates()
        website = await self.get_website()
        if website is None:
            return templates, None, None, [], []

        if website.template_id not in {template.id for template in templates}:
            current_template = await self.get_template(website.template_id, active_only=False)
            if current_template is not None:
                templates.append(current_template)

        draft = None
        if website.draft_version_id is not None:
            draft = await self._session.scalar(
                select(WebsiteVersion).where(
                    WebsiteVersion.tenant_id == self._tenant_id,
                    WebsiteVersion.website_id == website.id,
                    WebsiteVersion.id == website.draft_version_id,
                )
            )
        versions_result = await self._session.scalars(
            select(WebsiteVersion)
            .where(
                WebsiteVersion.tenant_id == self._tenant_id,
                WebsiteVersion.website_id == website.id,
            )
            .order_by(WebsiteVersion.version_number.desc())
        )
        assets_result = await self._session.scalars(
            select(WebsiteAsset)
            .where(
                WebsiteAsset.tenant_id == self._tenant_id,
                WebsiteAsset.website_id == website.id,
            )
            .order_by(WebsiteAsset.created_at.desc())
        )
        return templates, website, draft, list(versions_result), list(assets_result)

    async def validate_asset_references(
        self, website: TenantWebsite | None, content: dict[str, Any]
    ) -> bool:
        references: dict[str, str] = {}
        for field_name, expected_kind in (
            ("logo_asset_id", "logo"),
            ("banner_asset_id", "banner"),
        ):
            asset_id = content.get(field_name)
            if asset_id is not None:
                references[str(asset_id)] = expected_kind
        for image in content.get("gallery", []):
            references[str(image["asset_id"])] = "gallery"
        property_ids = {UUID(image["property_id"]) for image in content.get("property_images", [])}
        room_images = content.get("room_images", [])
        property_ids.update(UUID(image["property_id"]) for image in room_images)
        room_pairs = {
            (UUID(image["property_id"]), UUID(image["room_type_id"])) for image in room_images
        }
        for image in content.get("property_images", []):
            references[str(image["asset_id"])] = "gallery"
        for image in room_images:
            references[str(image["asset_id"])] = "gallery"
        if not references:
            if not property_ids and not room_pairs:
                return True
        if website is None:
            return False
        if property_ids:
            valid_property_ids = set(
                await self._session.scalars(
                    select(Property.id).where(
                        Property.tenant_id == self._tenant_id,
                        Property.id.in_(property_ids),
                    )
                )
            )
            if valid_property_ids != property_ids:
                return False
        if room_pairs:
            valid_room_pairs = set(
                (property_id, room_type_id)
                for property_id, room_type_id in await self._session.execute(
                    select(RoomType.property_id, RoomType.id)
                    .join(
                        Property,
                        (Property.tenant_id == RoomType.tenant_id)
                        & (Property.id == RoomType.property_id),
                    )
                    .where(
                        RoomType.tenant_id == self._tenant_id,
                        RoomType.id.in_({room_id for _, room_id in room_pairs}),
                    )
                )
            )
            if valid_room_pairs != room_pairs:
                return False
        if not references:
            return True
        assets = await self._session.scalars(
            select(WebsiteAsset).where(
                WebsiteAsset.tenant_id == self._tenant_id,
                WebsiteAsset.website_id == website.id,
                WebsiteAsset.id.in_([UUID(asset_id) for asset_id in references]),
            )
        )
        return {str(asset.id): asset.kind for asset in assets} == references

    async def save_draft(
        self, template: WebsiteTemplate, content: dict[str, Any]
    ) -> tuple[TenantWebsite, WebsiteVersion]:
        website = await self.get_website_for_update()
        if website is None:
            website = TenantWebsite(
                tenant_id=self._tenant_id,
                template_id=template.id,
                status="draft",
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
            self._session.add(website)
            await self._session.flush()
        else:
            website.template_id = template.id
            website.updated_by_user_id = self._user_id

        version_number = await self._next_version_number(website.id)
        version = WebsiteVersion(
            tenant_id=self._tenant_id,
            website_id=website.id,
            version_number=version_number,
            status="draft",
            content={"template_id": str(template.id), **content},
            created_by_user_id=self._user_id,
        )
        self._session.add(version)
        await self._session.flush()
        website.draft_version_id = version.id
        self._audit("company.website_draft_saved", website.id)
        await self._session.flush()
        return website, version

    async def publish_draft(self) -> tuple[TenantWebsite, WebsiteVersion] | None:
        website = await self.get_website_for_update()
        if website is None or website.draft_version_id is None:
            return None
        draft = await self._session.scalar(
            select(WebsiteVersion).where(
                WebsiteVersion.tenant_id == self._tenant_id,
                WebsiteVersion.website_id == website.id,
                WebsiteVersion.id == website.draft_version_id,
            )
        )
        if draft is None:
            return None
        published = WebsiteVersion(
            tenant_id=self._tenant_id,
            website_id=website.id,
            version_number=await self._next_version_number(website.id),
            status="published",
            content=draft.content,
            published_at=datetime.now(UTC),
            created_by_user_id=self._user_id,
        )
        self._session.add(published)
        await self._session.flush()
        website.published_version_id = published.id
        website.status = "published"
        website.updated_by_user_id = self._user_id
        self._audit("company.website_published", website.id)
        await self._session.flush()
        return website, published

    async def rollback(self, version_id: UUID) -> tuple[TenantWebsite, WebsiteVersion] | None:
        website = await self.get_website_for_update()
        if website is None:
            return None
        source = await self._session.scalar(
            select(WebsiteVersion).where(
                WebsiteVersion.tenant_id == self._tenant_id,
                WebsiteVersion.website_id == website.id,
                WebsiteVersion.id == version_id,
            )
        )
        if source is None:
            return None
        template_id = UUID(source.content["template_id"])
        template = await self.get_template(template_id, active_only=False)
        if template is None:
            return None
        content = {key: value for key, value in source.content.items() if key != "template_id"}
        if not await self.validate_asset_references(website, content):
            return None
        website.template_id = template.id
        version = WebsiteVersion(
            tenant_id=self._tenant_id,
            website_id=website.id,
            version_number=await self._next_version_number(website.id),
            status="draft",
            content=source.content,
            created_by_user_id=self._user_id,
        )
        self._session.add(version)
        await self._session.flush()
        website.draft_version_id = version.id
        website.updated_by_user_id = self._user_id
        self._audit("company.website_rolled_back", website.id)
        await self._session.flush()
        return website, version

    async def create_asset(
        self,
        *,
        kind: str,
        blob_key: str,
        media_type: str,
        original_filename: str,
        byte_length: int,
    ) -> WebsiteAsset | None:
        website = await self.get_website()
        if website is None or website.draft_version_id is None:
            return None
        asset = WebsiteAsset(
            tenant_id=self._tenant_id,
            website_id=website.id,
            blob_key=blob_key,
            kind=kind,
            media_type=media_type,
            original_filename=original_filename,
            byte_length=byte_length,
            created_by_user_id=self._user_id,
        )
        self._session.add(asset)
        self._audit("company.website_asset_uploaded", website.id)
        await self._session.flush()
        return asset

    async def get_asset(self, asset_id: UUID) -> WebsiteAsset | None:
        website = await self.get_website()
        if website is None:
            return None
        return await self._session.scalar(
            select(WebsiteAsset).where(
                WebsiteAsset.tenant_id == self._tenant_id,
                WebsiteAsset.website_id == website.id,
                WebsiteAsset.id == asset_id,
            )
        )

    async def delete_asset(self, asset_id: UUID) -> bool:
        asset = await self.get_asset(asset_id)
        if asset is None:
            return False
        await self._session.delete(asset)
        await self._session.flush()
        return True

    async def list_contact_submissions(self) -> list[WebsiteContactSubmission]:
        website = await self.get_website()
        if website is None:
            return []
        result = await self._session.scalars(
            select(WebsiteContactSubmission)
            .where(
                WebsiteContactSubmission.tenant_id == self._tenant_id,
                WebsiteContactSubmission.website_id == website.id,
            )
            .order_by(WebsiteContactSubmission.submitted_at.desc())
        )
        return list(result)

    async def _next_version_number(self, website_id: UUID) -> int:
        current = await self._session.scalar(
            select(func.max(WebsiteVersion.version_number)).where(
                WebsiteVersion.tenant_id == self._tenant_id,
                WebsiteVersion.website_id == website_id,
            )
        )
        return (current or 0) + 1


class PublicWebsiteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_active_tenants(self) -> list[Tenant]:
        tenants = await self._session.scalars(
            select(Tenant).where(Tenant.status == "active").order_by(Tenant.slug, Tenant.id)
        )
        return list(tenants)

    async def resolve_tenant(self, tenant_slug: str) -> Tenant | None:
        return await self._session.scalar(
            select(Tenant).where(Tenant.slug == tenant_slug, Tenant.status == "active")
        )

    async def get_directory_listing(self, tenant: Tenant) -> dict[str, Any] | None:
        rows = await self._session.execute(
            select(
                Company.display_name.label("company_name"),
                Company.brand_primary_color,
                Company.brand_accent_color,
                WebsiteVersion.content,
                WebsiteTemplate.template_schema,
            )
            .select_from(TenantWebsite)
            .join(
                Company,
                and_(
                    Company.tenant_id == TenantWebsite.tenant_id,
                    Company.status == "active",
                ),
            )
            .join(
                WebsiteVersion,
                and_(
                    WebsiteVersion.tenant_id == TenantWebsite.tenant_id,
                    WebsiteVersion.website_id == TenantWebsite.id,
                    WebsiteVersion.id == TenantWebsite.published_version_id,
                ),
            )
            .join(
                WebsiteTemplate,
                cast(WebsiteTemplate.id, String)
                == WebsiteVersion.content["template_id"].as_string(),
            )
            .where(
                TenantWebsite.tenant_id == tenant.id,
                TenantWebsite.status == "published",
                TenantWebsite.published_version_id.is_not(None),
                Company.tenant_id == tenant.id,
                WebsiteVersion.tenant_id == tenant.id,
            )
            .limit(1)
        )
        listing = rows.mappings().first()
        if listing is None:
            return None
        template_schema = listing["template_schema"]
        if not (
            isinstance(template_schema, dict)
            and template_schema.get("layout") in SUPPORTED_TEMPLATE_LAYOUTS
        ):
            return None
        content = listing["content"]
        return {
            "tenant_slug": tenant.slug,
            "company_name": listing["company_name"],
            "hero_title": content["hero_title"],
            "hero_subtitle": content.get("hero_subtitle", ""),
            "brand_primary_color": listing["brand_primary_color"],
            "brand_accent_color": listing["brand_accent_color"],
        }

    async def get_published_site(
        self, tenant: Tenant
    ) -> tuple[Company, TenantWebsite, WebsiteVersion, WebsiteTemplate] | None:
        website = await self._session.scalar(
            select(TenantWebsite).where(
                TenantWebsite.tenant_id == tenant.id,
                TenantWebsite.status == "published",
                TenantWebsite.published_version_id.is_not(None),
            )
        )
        if website is None or website.published_version_id is None:
            return None
        company = await self._session.scalar(
            select(Company).where(
                Company.tenant_id == tenant.id,
                Company.status == "active",
            )
        )
        version = await self._session.scalar(
            select(WebsiteVersion).where(
                WebsiteVersion.tenant_id == tenant.id,
                WebsiteVersion.website_id == website.id,
                WebsiteVersion.id == website.published_version_id,
            )
        )
        if company is None or version is None:
            return None
        try:
            template_id = UUID(version.content["template_id"])
        except (KeyError, ValueError):
            return None
        template = await self._session.scalar(
            select(WebsiteTemplate).where(WebsiteTemplate.id == template_id)
        )
        if template is None or not _supports_template_layout(template):
            return None
        return company, website, version, template

    async def list_properties(self, tenant_id: UUID) -> list[dict[str, Any]]:
        properties = await self._session.scalars(
            select(Property)
            .where(Property.tenant_id == tenant_id, Property.status == "active")
            .order_by(Property.name, Property.id)
        )
        result: list[dict[str, Any]] = []
        for property_record in properties:
            room_type_rows = await self._session.execute(
                select(RoomType, func.count(Room.id))
                .outerjoin(
                    Room,
                    and_(
                        Room.tenant_id == RoomType.tenant_id,
                        Room.property_id == RoomType.property_id,
                        Room.room_type_id == RoomType.id,
                        Room.operational_status == "active",
                    ),
                )
                .where(
                    RoomType.tenant_id == tenant_id,
                    RoomType.property_id == property_record.id,
                    RoomType.status == "active",
                )
                .group_by(RoomType.id)
                .order_by(RoomType.name, RoomType.id)
            )
            facility_rows = await self._session.execute(
                select(Facility)
                .join(
                    PropertyFacility,
                    and_(
                        PropertyFacility.tenant_id == Facility.tenant_id,
                        PropertyFacility.facility_id == Facility.id,
                    ),
                )
                .where(
                    PropertyFacility.tenant_id == tenant_id,
                    PropertyFacility.property_id == property_record.id,
                )
                .order_by(Facility.name, Facility.id)
            )
            result.append(
                {
                    "id": property_record.id,
                    "name": property_record.name,
                    "address": property_record.address_line1,
                    "city": property_record.city,
                    "region": property_record.region,
                    "country_code": property_record.country_code,
                    "image_url": None,
                    "image_alt_text": None,
                    "room_types": [
                        {
                            "id": room_type.id,
                            "name": room_type.name,
                            "description": room_type.description,
                            "base_occupancy": room_type.base_occupancy,
                            "max_occupancy": room_type.max_occupancy,
                            "room_count": room_count,
                            "image_url": None,
                            "image_alt_text": None,
                            "images": [],
                        }
                        for room_type, room_count in room_type_rows
                    ],
                    "facilities": [
                        {"name": facility.name, "description": facility.description}
                        for facility in facility_rows.scalars()
                    ],
                }
            )
        return result

    async def list_assets(self, tenant_id: UUID, website_id: UUID) -> list[WebsiteAsset]:
        result = await self._session.scalars(
            select(WebsiteAsset).where(
                WebsiteAsset.tenant_id == tenant_id,
                WebsiteAsset.website_id == website_id,
            )
        )
        return list(result)
