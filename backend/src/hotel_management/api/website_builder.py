from io import BytesIO
from pathlib import PurePath
from typing import Annotated, Literal, NoReturn
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.dependencies import (
    get_db_session,
    get_tenant_database,
    require_permission,
)
from hotel_management.api.website_builder_schemas import (
    PublicCompanyDirectoryResponse,
    PublicWebsiteResponse,
    WebsiteAssetResponse,
    WebsiteContactRequest,
    WebsiteContactSubmissionResponse,
    WebsiteEditorResponse,
    WebsitePublishResponse,
    WebsiteRollbackRequest,
    WebsiteSaveRequest,
    WebsiteVersionSummary,
)
from hotel_management.core.config import Settings
from hotel_management.core.rate_limit import contact_rate_limiter
from hotel_management.db.models import WebsiteAsset, WebsiteContactSubmission
from hotel_management.db.tenant import TenantDatabase
from hotel_management.db.website_builder_repositories import PublicWebsiteRepository
from hotel_management.services.website_builder import (
    WebsiteAssetNotFound,
    WebsiteBuilderService,
    WebsiteNotFound,
    WebsiteTemplateUnavailable,
    public_asset_referenced,
    resolve_public_website,
)
from hotel_management.services.website_media_storage import (
    AzureBlobMediaStorage,
    BlobStorageNotConfigured,
)

company_router = APIRouter(
    prefix="/api/v1/company-admin/website",
    tags=["company website builder"],
)
public_router = APIRouter(
    prefix="/api/v1/public/websites",
    tags=["public websites"],
)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_IMAGE_TYPES: dict[str, tuple[bytes, str]] = {
    "png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    "jpeg": (b"\xff\xd8\xff", "image/jpeg"),
    "webp": (b"RIFF", "image/webp"),
}


def _service(database: TenantDatabase) -> WebsiteBuilderService:
    return WebsiteBuilderService(database)


def _require_mutation(request: Request) -> None:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)


def _settings_for_storage(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    if not isinstance(settings, Settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Website media storage is not configured.",
        )
    return settings


def _asset_url(asset: WebsiteAsset) -> str:
    return f"/api/v1/company-admin/website/assets/{asset.id}/content"


def _asset_response(asset: WebsiteAsset) -> WebsiteAssetResponse:
    return WebsiteAssetResponse(
        id=asset.id,
        kind=asset.kind,
        media_type=asset.media_type,
        original_filename=asset.original_filename,
        byte_length=asset.byte_length,
        url=_asset_url(asset),
    )


def _raise_website_conflict(error: IntegrityError) -> NoReturn:
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    constraint = getattr(diagnostic, "constraint_name", None) or getattr(
        original, "constraint_name", None
    )
    if constraint in {"uq_tenant_websites_tenant_id", "uq_website_versions_number"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The website changed in another request. Reload and try again.",
        ) from error
    raise error


@company_router.get("", response_model=WebsiteEditorResponse)
async def get_company_website(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
) -> WebsiteEditorResponse:
    return await _service(database).get_editor()


@company_router.put("", response_model=WebsiteEditorResponse)
async def save_company_website(
    payload: WebsiteSaveRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
) -> WebsiteEditorResponse:
    _require_mutation(request)
    try:
        await _service(database).save_draft(payload.template_id, payload.content)
    except WebsiteTemplateUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The selected website template is not available.",
        ) from exc
    except WebsiteAssetNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An image does not belong to this website or has the wrong image role.",
        ) from exc
    except IntegrityError as exc:
        _raise_website_conflict(exc)
    return await _service(database).get_editor()


@company_router.post("/publish", response_model=WebsitePublishResponse)
async def publish_company_website(
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
) -> WebsitePublishResponse:
    _require_mutation(request)
    try:
        website, version = await _service(database).publish()
    except WebsiteNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Save a website draft before publishing.",
        ) from exc
    except WebsiteTemplateUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The selected website template is no longer available.",
        ) from exc
    except WebsiteAssetNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A website image is missing or belongs to another website.",
        ) from exc
    except IntegrityError as exc:
        _raise_website_conflict(exc)
    return WebsitePublishResponse(
        website_id=website.id,
        version=WebsiteVersionSummary(
            id=version.id,
            version_number=version.version_number,
            status=version.status,
            created_at=version.created_at,
            published_at=version.published_at,
        ),
    )


@company_router.post("/rollback", response_model=WebsiteEditorResponse)
async def rollback_company_website(
    payload: WebsiteRollbackRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
) -> WebsiteEditorResponse:
    _require_mutation(request)
    try:
        await _service(database).rollback(payload.version_id)
    except WebsiteNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website version not found for this company.",
        ) from exc
    except IntegrityError as exc:
        _raise_website_conflict(exc)
    return await _service(database).get_editor()


@company_router.post("/assets", response_model=WebsiteAssetResponse, status_code=201)
async def upload_company_website_asset(
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
    file: Annotated[UploadFile, File()],
    kind: Annotated[Literal["logo", "banner", "gallery"], Form()],
) -> WebsiteAssetResponse:
    _require_mutation(request)
    service = _service(database)
    if (await service.get_editor()).website is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Save a website draft before uploading images.",
        )
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Website images must be 10 MB or smaller.",
        )
    try:
        data, media_type, extension = _reencode_image(data)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a valid PNG, JPEG, or WebP image.",
        ) from exc
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Website images must be 10 MB or smaller after processing.",
        )
    settings = _settings_for_storage(request)
    blob_key = f"{database.context.tenant_id}/{uuid4()}.{extension}"
    original_filename = PurePath((file.filename or "image").replace("\\", "/")).name[:255]
    try:
        asset = await service.create_asset(
            kind=kind,
            blob_key=blob_key,
            media_type=media_type,
            original_filename=original_filename or "image",
            byte_length=len(data),
        )
    except WebsiteNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Save a website draft before uploading images.",
        ) from exc
    try:
        await AzureBlobMediaStorage(settings).upload(blob_key, data, media_type)
    except BlobStorageNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Website media storage is not configured.",
        ) from exc
    except Exception as exc:
        try:
            await service.delete_asset(asset.id)
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The website image could not be stored.",
        ) from exc
    return _asset_response(asset)


@company_router.get("/assets/{asset_id}/content")
async def get_company_website_asset_content(
    asset_id: UUID,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("websites.manage"))],
) -> Response:
    try:
        asset = await _service(database).get_asset(asset_id)
    except WebsiteAssetNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website image not found.",
        ) from exc
    try:
        data = await AzureBlobMediaStorage(_settings_for_storage(request)).download(asset.blob_key)
    except BlobStorageNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Website media storage is not configured.",
        ) from exc
    return Response(
        content=data,
        media_type=asset.media_type,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@company_router.get("/contacts", response_model=list[WebsiteContactSubmissionResponse])
async def list_website_contact_submissions(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("website.contacts.read"))],
) -> list[WebsiteContactSubmissionResponse]:
    records = await _service(database).list_contact_submissions()
    return [
        WebsiteContactSubmissionResponse(
            id=record.id,
            name=record.sender_name,
            email=record.sender_email,
            subject=record.subject,
            message=record.message,
            submitted_at=record.submitted_at,
        )
        for record in records
    ]


@public_router.get("/directory", response_model=PublicCompanyDirectoryResponse)
async def get_public_company_directory(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicCompanyDirectoryResponse:
    repository = PublicWebsiteRepository(session)
    items = []
    async with session.begin():
        for tenant in await repository.list_active_tenants():
            await session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": str(tenant.id)},
            )
            listing = await repository.get_directory_listing(tenant)
            if listing is not None:
                items.append(listing)
    items.sort(key=lambda item: (item["company_name"].casefold(), item["tenant_slug"]))
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return PublicCompanyDirectoryResponse(items=items)


@public_router.get("/{tenant_slug}", response_model=PublicWebsiteResponse)
async def get_public_website(
    tenant_slug: str,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicWebsiteResponse:
    try:
        async with session.begin():
            website, _, _ = await resolve_public_website(session, tenant_slug)
    except WebsiteNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website not found.",
        ) from exc
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return website


@public_router.get("/{tenant_slug}/media/{asset_id}")
async def get_public_website_asset(
    tenant_slug: str,
    asset_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    try:
        async with session.begin():
            _, tenant, resolved = await resolve_public_website(session, tenant_slug)
            asset = resolved["assets"].get(str(asset_id))
            if (
                asset is None
                or not public_asset_referenced(resolved["content"], asset_id)
            ):
                raise WebsiteAssetNotFound
            media_type = asset.media_type
            blob_key = asset.blob_key
    except WebsiteNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website image not found.",
        ) from exc
    except WebsiteAssetNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website image not found.",
        ) from exc
    try:
        data = await AzureBlobMediaStorage(_settings_for_storage(request)).download(blob_key)
    except BlobStorageNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Website media storage is not configured.",
        ) from exc
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@public_router.post("/{tenant_slug}/contact", status_code=202)
async def submit_public_website_contact(
    tenant_slug: str,
    payload: WebsiteContactRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    if not contact_rate_limiter.is_allowed((tenant_slug, client_ip)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many contact submissions. Try again later.",
        )
    async with session.begin():
        repository = PublicWebsiteRepository(session)
        tenant = await repository.resolve_tenant(tenant_slug)
        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Website not found.",
            )
        await session.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant.id)},
        )
        site = await repository.get_published_site(tenant)
        if site is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Website not found.",
            )
        _, website, _, _ = site
        record = WebsiteContactSubmission(
            tenant_id=tenant.id,
            website_id=website.id,
            sender_name=payload.name,
            sender_email=payload.email,
            subject=payload.subject,
            message=payload.message,
        )
        session.add(record)
        await session.flush()
    return {"message": "Your message has been sent."}


def _detect_image_type(data: bytes) -> tuple[str, str]:
    if data.startswith(ALLOWED_IMAGE_TYPES["png"][0]):
        return "image/png", "png"
    if data.startswith(ALLOWED_IMAGE_TYPES["jpeg"][0]):
        return "image/jpeg", "jpg"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="Upload a valid PNG, JPEG, or WebP image.",
    )


def _reencode_image(data: bytes) -> tuple[bytes, str, str]:
    from PIL import Image, ImageOps

    media_type, extension = _detect_image_type(data)
    source = BytesIO(data)
    with Image.open(source) as image:
        image.verify()
    source.seek(0)
    with Image.open(source) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Website images contain too many pixels.",
            )
        normalized = ImageOps.exif_transpose(image)
        if media_type == "image/jpeg":
            normalized = normalized.convert("RGB")
            image_format = "JPEG"
            save_options = {"quality": 85, "optimize": True, "progressive": True}
        elif media_type == "image/webp":
            has_alpha = normalized.mode in {"RGBA", "LA"} or "transparency" in normalized.info
            normalized = normalized.convert("RGBA" if has_alpha else "RGB")
            image_format = "WEBP"
            save_options = {"quality": 85, "method": 6}
        else:
            normalized = normalized.convert("RGBA")
            image_format = "PNG"
            save_options = {"optimize": True}
        output = BytesIO()
        normalized.save(output, format=image_format, **save_options)
    return output.getvalue(), media_type, extension
