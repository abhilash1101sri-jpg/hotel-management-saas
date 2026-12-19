from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import WebsiteTemplate
from hotel_management.db.tenant import PlatformAdminAccessContext


@dataclass(frozen=True)
class PlatformWebsiteTemplate:
    id: UUID
    code: str
    version: int
    name: str
    template_schema: dict[str, Any]
    is_active: bool
    created_at: datetime


@dataclass(frozen=True)
class PlatformWebsiteTemplatePage:
    items: list[PlatformWebsiteTemplate]
    total: int


def _to_template(template: WebsiteTemplate) -> PlatformWebsiteTemplate:
    return PlatformWebsiteTemplate(
        id=template.id,
        code=template.code,
        version=template.version,
        name=template.name,
        template_schema=template.template_schema,
        is_active=template.is_active,
        created_at=template.created_at,
    )


class PlatformWebsiteTemplateRepository:
    def __init__(self, session: AsyncSession, context: PlatformAdminAccessContext) -> None:
        self._session = session
        self._context = context

    async def list_templates(
        self,
        *,
        offset: int,
        limit: int,
        active_only: bool | None,
    ) -> PlatformWebsiteTemplatePage:
        conditions = []
        if active_only is not None:
            conditions.append(WebsiteTemplate.is_active.is_(active_only))
        total = await self._session.scalar(
            select(func.count(WebsiteTemplate.id)).where(*conditions)
        )
        templates = await self._session.scalars(
            select(WebsiteTemplate)
            .where(*conditions)
            .order_by(WebsiteTemplate.code, WebsiteTemplate.version.desc())
            .offset(offset)
            .limit(limit)
        )
        return PlatformWebsiteTemplatePage(
            items=[_to_template(template) for template in templates],
            total=total or 0,
        )

    async def create_version(
        self,
        *,
        code: str,
        name: str,
        template_schema: dict[str, Any],
    ) -> PlatformWebsiteTemplate:
        await self._lock_code(code)
        latest_version = await self._session.scalar(
            select(func.max(WebsiteTemplate.version)).where(WebsiteTemplate.code == code)
        )
        await self._session.execute(
            update(WebsiteTemplate)
            .where(WebsiteTemplate.code == code, WebsiteTemplate.is_active.is_(True))
            .values(is_active=False)
        )
        template = WebsiteTemplate(
            code=code,
            version=(latest_version or 0) + 1,
            name=name,
            template_schema=template_schema,
            is_active=True,
        )
        self._session.add(template)
        await self._session.flush()
        return _to_template(template)

    async def set_active(
        self,
        *,
        template_id: UUID,
        is_active: bool,
    ) -> PlatformWebsiteTemplate | None:
        template = await self._session.get(WebsiteTemplate, template_id)
        if template is None:
            return None
        await self._lock_code(template.code)
        if is_active:
            await self._session.execute(
                update(WebsiteTemplate)
                .where(
                    WebsiteTemplate.code == template.code,
                    WebsiteTemplate.id != template_id,
                    WebsiteTemplate.is_active.is_(True),
                )
                .values(is_active=False)
            )
        template.is_active = is_active
        await self._session.flush()
        return _to_template(template)

    async def _lock_code(self, code: str) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:code, 1))"),
            {"code": code},
        )
