from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.website_builder_schemas import (
    PublicRoomImage,
    PublicWebsiteContent,
    PublicWebsiteResponse,
    WebsiteAssetResponse,
    WebsiteContent,
    WebsiteEditorResponse,
    WebsiteEditorState,
    WebsiteGalleryImage,
    WebsiteRoomImage,
    WebsiteTemplateSummary,
    WebsiteVersionSummary,
)
from hotel_management.db.models import (
    Tenant,
    TenantWebsite,
    WebsiteAsset,
    WebsiteContactSubmission,
    WebsiteTemplate,
    WebsiteVersion,
)
from hotel_management.db.tenant import TenantDatabase
from hotel_management.db.website_builder_repositories import (
    PublicWebsiteRepository,
    WebsiteBuilderRepository,
)


class WebsiteNotFound(Exception):
    pass


class WebsiteTemplateUnavailable(Exception):
    pass


class WebsiteAssetNotFound(Exception):
    pass


def _template_summary(template: WebsiteTemplate) -> WebsiteTemplateSummary:
    return WebsiteTemplateSummary(
        id=template.id,
        code=template.code,
        version=template.version,
        name=template.name,
        template_schema=template.template_schema,
    )


def _version_summary(version: WebsiteVersion) -> WebsiteVersionSummary:
    return WebsiteVersionSummary(
        id=version.id,
        version_number=version.version_number,
        status=version.status,
        created_at=version.created_at,
        published_at=version.published_at,
    )


def _asset_response(asset: WebsiteAsset, *, public_url: str) -> WebsiteAssetResponse:
    return WebsiteAssetResponse(
        id=asset.id,
        kind=asset.kind,
        media_type=asset.media_type,
        original_filename=asset.original_filename,
        byte_length=asset.byte_length,
        url=public_url,
    )


class WebsiteBuilderService:
    def __init__(self, database: TenantDatabase) -> None:
        self._repository = WebsiteBuilderRepository(database)

    async def get_editor(self) -> WebsiteEditorResponse:
        templates, website, draft, versions, assets = await self._repository.get_editor_data()
        company, tenant, properties = await self._repository.get_preview_data()
        state = None
        if website is not None:
            content = None
            if draft is not None:
                content = WebsiteContent.model_validate(
                    {key: value for key, value in draft.content.items() if key != "template_id"}
                )
            state = WebsiteEditorState(
                id=website.id,
                template_id=website.template_id,
                status=website.status,
                draft_version_id=website.draft_version_id,
                published_version_id=website.published_version_id,
                draft_content=content,
                assets=[
                    _asset_response(
                        asset,
                        public_url=f"/api/v1/company-admin/website/assets/{asset.id}/content",
                    )
                    for asset in assets
                ],
                versions=[_version_summary(version) for version in versions],
            )
        return WebsiteEditorResponse(
            templates=[_template_summary(template) for template in templates],
            website=state,
            company_name=company.display_name if company else "",
            brand_primary_color=company.brand_primary_color if company else None,
            brand_accent_color=company.brand_accent_color if company else None,
            tenant_slug=tenant.slug if tenant else "",
            properties=properties,
        )

    async def save_draft(
        self, template_id: UUID, content: WebsiteContent
    ) -> tuple[TenantWebsite, WebsiteVersion]:
        template = await self._repository.get_template(template_id)
        if template is None:
            raise WebsiteTemplateUnavailable
        website = await self._repository.get_website()
        values = content.model_dump(mode="json")
        if not await self._repository.validate_asset_references(website, values):
            raise WebsiteAssetNotFound
        return await self._repository.save_draft(template, values)

    async def publish(self) -> tuple[TenantWebsite, WebsiteVersion]:
        website = await self._repository.get_website_for_update()
        if website is None or website.draft_version_id is None:
            raise WebsiteNotFound
        templates, _, draft, _, _ = await self._repository.get_editor_data()
        if draft is None:
            raise WebsiteNotFound
        try:
            template_id = UUID(draft.content["template_id"])
        except (KeyError, ValueError):
            raise WebsiteTemplateUnavailable from None
        template = next((item for item in templates if item.id == template_id), None)
        if template is None or not template.is_active:
            raise WebsiteTemplateUnavailable
        content = WebsiteContent.model_validate(
            {key: value for key, value in draft.content.items() if key != "template_id"}
        )
        if not await self._repository.validate_asset_references(
            website, content.model_dump(mode="json")
        ):
            raise WebsiteAssetNotFound
        result = await self._repository.publish_draft()
        if result is None:
            raise WebsiteNotFound
        return result

    async def rollback(self, version_id: UUID) -> tuple[TenantWebsite, WebsiteVersion]:
        result = await self._repository.rollback(version_id)
        if result is None:
            raise WebsiteNotFound
        return result

    async def create_asset(
        self,
        *,
        kind: str,
        blob_key: str,
        media_type: str,
        original_filename: str,
        byte_length: int,
    ) -> WebsiteAsset:
        asset = await self._repository.create_asset(
            kind=kind,
            blob_key=blob_key,
            media_type=media_type,
            original_filename=original_filename,
            byte_length=byte_length,
        )
        if asset is None:
            raise WebsiteNotFound
        return asset

    async def get_asset(self, asset_id: UUID) -> WebsiteAsset:
        asset = await self._repository.get_asset(asset_id)
        if asset is None:
            raise WebsiteAssetNotFound
        return asset

    async def delete_asset(self, asset_id: UUID) -> None:
        await self._repository.delete_asset(asset_id)

    async def list_contact_submissions(self) -> list[WebsiteContactSubmission]:
        return await self._repository.list_contact_submissions()


async def resolve_public_website(
    session: AsyncSession, tenant_slug: str
) -> tuple[PublicWebsiteResponse, Tenant, dict[str, Any]]:
    tenant = await PublicWebsiteRepository(session).resolve_tenant(tenant_slug)
    if tenant is None:
        raise WebsiteNotFound
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant.id)},
    )
    repository = PublicWebsiteRepository(session)
    site = await repository.get_published_site(tenant)
    if site is None:
        raise WebsiteNotFound
    company, website, version, template = site
    raw_content = dict(version.content)
    content = WebsiteContent.model_validate(
        {key: value for key, value in raw_content.items() if key != "template_id"}
    )
    assets = await repository.list_assets(tenant.id, website.id)
    assets_by_id = {str(asset.id): asset for asset in assets}

    def public_asset_url(asset_id: UUID | None) -> str | None:
        if asset_id is None or str(asset_id) not in assets_by_id:
            return None
        return f"/api/v1/public/websites/{tenant_slug}/media/{asset_id}"

    gallery = [
        WebsiteGalleryImage.model_validate(image)
        for image in content.gallery
        if str(image.asset_id) in assets_by_id
    ]
    public_content = PublicWebsiteContent(
        hero_title=content.hero_title,
        hero_subtitle=content.hero_subtitle,
        about_html=content.about_html,
        contact_email=content.contact_email,
        contact_phone=content.contact_phone,
        contact_address=content.contact_address,
        logo_url=public_asset_url(content.logo_asset_id),
        banner_url=public_asset_url(content.banner_asset_id),
        gallery=[
            {
                "url": public_asset_url(image.asset_id),
                "alt_text": image.alt_text,
            }
            for image in gallery
            if public_asset_url(image.asset_id) is not None
        ],
    )
    public_website = PublicWebsiteResponse(
        company_name=company.display_name,
        brand_primary_color=company.brand_primary_color,
        brand_accent_color=company.brand_accent_color,
        template=_template_summary(template),
        content=public_content,
        properties=await repository.list_properties(tenant.id),
    )
    property_images = {str(image.property_id): image for image in content.property_images}
    room_images_by_room: dict[tuple[str, str], list[WebsiteRoomImage]] = {}
    for image in content.room_images:
        room_key = (str(image.property_id), str(image.room_type_id))
        room_images_by_room.setdefault(room_key, []).append(image)
    gallery_alt_text = {str(image.asset_id): image.alt_text for image in gallery}
    for property_record in public_website.properties:
        image = property_images.get(str(property_record.id))
        if image is not None:
            property_record.image_url = public_asset_url(image.asset_id)
            property_record.image_alt_text = gallery_alt_text.get(str(image.asset_id))
        for room_type in property_record.room_types:
            room_images = room_images_by_room.get((str(property_record.id), str(room_type.id)), [])
            room_type.images = [
                PublicRoomImage(
                    url=asset_url,
                    alt_text=image.alt_text
                    or gallery_alt_text.get(str(image.asset_id))
                    or room_type.name,
                )
                for image in room_images
                if (asset_url := public_asset_url(image.asset_id)) is not None
            ]
            if room_type.images:
                room_type.image_url = room_type.images[0].url
                room_type.image_alt_text = room_type.images[0].alt_text
    return (
        public_website,
        tenant,
        {
            "website": website,
            "version": version,
            "content": raw_content,
            "assets": assets_by_id,
        },
    )


def public_asset_referenced(content: dict[str, Any], asset_id: UUID) -> bool:
    value = str(asset_id)
    return value in {
        str(content.get("logo_asset_id")),
        str(content.get("banner_asset_id")),
        *(str(image.get("asset_id")) for image in content.get("gallery", [])),
        *(str(image.get("asset_id")) for image in content.get("property_images", [])),
        *(str(image.get("asset_id")) for image in content.get("room_images", [])),
    }
