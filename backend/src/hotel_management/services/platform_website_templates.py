from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.platform_template_repositories import (
    PlatformWebsiteTemplate,
    PlatformWebsiteTemplatePage,
    PlatformWebsiteTemplateRepository,
)
from hotel_management.db.tenant import audited_platform_access_transaction


class WebsiteTemplateNotFound(Exception):
    pass


async def list_platform_website_templates(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    offset: int,
    limit: int,
    active_only: bool | None,
) -> PlatformWebsiteTemplatePage:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.website_templates_listed",
        request_id=request_id,
        details={"scope": "website_template_catalog"},
    ) as context:
        return await PlatformWebsiteTemplateRepository(session, context).list_templates(
            offset=offset,
            limit=limit,
            active_only=active_only,
        )


async def create_platform_website_template_version(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    code: str,
    name: str,
    template_schema: dict[str, Any],
    reason: str,
) -> PlatformWebsiteTemplate:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.website_template_version_created",
        request_id=request_id,
        details={"code": code, "reason": reason},
    ) as context:
        return await PlatformWebsiteTemplateRepository(session, context).create_version(
            code=code,
            name=name,
            template_schema=template_schema,
        )


async def set_platform_website_template_active(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    template_id: UUID,
    is_active: bool,
    reason: str,
) -> PlatformWebsiteTemplate:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.website_template_status_changed",
        request_id=request_id,
        details={
            "template_id": str(template_id),
            "is_active": str(is_active),
            "reason": reason,
        },
    ) as context:
        template = await PlatformWebsiteTemplateRepository(session, context).set_active(
            template_id=template_id,
            is_active=is_active,
        )
        if template is None:
            raise WebsiteTemplateNotFound
        return template
