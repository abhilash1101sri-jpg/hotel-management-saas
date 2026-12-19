from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from hotel_management.api.auth_schemas import ApiModel
from hotel_management.core.validation import normalize_email


class WebsiteGalleryImage(ApiModel):
    asset_id: UUID
    alt_text: str = Field(min_length=1, max_length=250)

    @field_validator("alt_text")
    @classmethod
    def normalize_alt_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Gallery image alternative text must not be blank.")
        return normalized


class WebsitePropertyImage(ApiModel):
    property_id: UUID
    asset_id: UUID


class WebsiteRoomImage(ApiModel):
    property_id: UUID
    room_type_id: UUID
    asset_id: UUID
    alt_text: str = Field(default="", max_length=250)

    @field_validator("alt_text")
    @classmethod
    def normalize_alt_text(cls, value: str) -> str:
        return value.strip()


class WebsiteContent(ApiModel):
    hero_title: str = Field(min_length=1, max_length=120)
    hero_subtitle: str = Field(default="", max_length=240)
    about_html: str = Field(default="", max_length=12000)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_address: str | None = Field(default=None, max_length=500)
    logo_asset_id: UUID | None = None
    banner_asset_id: UUID | None = None
    gallery: list[WebsiteGalleryImage] = Field(default_factory=list, max_length=20)
    property_images: list[WebsitePropertyImage] = Field(default_factory=list, max_length=100)
    room_images: list[WebsiteRoomImage] = Field(default_factory=list, max_length=300)

    @field_validator("hero_title", "hero_subtitle", "contact_phone", "contact_address")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("about_html")
    @classmethod
    def sanitize_about_html(cls, value: str) -> str:
        import nh3

        return nh3.clean(
            value.strip(),
            tags={"p", "br", "strong", "em", "ul", "ol", "li", "a"},
            attributes={"a": {"href", "title"}},
            url_schemes={"http", "https", "mailto"},
        )

    @field_validator("contact_email")
    @classmethod
    def normalize_contact_email(cls, value: str | None) -> str | None:
        return normalize_email(value) if value is not None else None

    @model_validator(mode="after")
    def require_hero_title(self) -> "WebsiteContent":
        if not self.hero_title:
            raise ValueError("Hero title must not be blank.")
        if len({image.property_id for image in self.property_images}) != len(self.property_images):
            raise ValueError("A property can have only one featured image.")
        room_image_keys = {
            (image.property_id, image.room_type_id, image.asset_id) for image in self.room_images
        }
        if len(room_image_keys) != len(self.room_images):
            raise ValueError("A room image cannot be assigned to a room type more than once.")
        return self


class WebsiteSaveRequest(ApiModel):
    template_id: UUID
    content: WebsiteContent


class WebsiteTemplateSummary(ApiModel):
    id: UUID
    code: str
    version: int
    name: str
    template_schema: dict[str, Any]


class WebsiteAssetResponse(ApiModel):
    id: UUID
    kind: Literal["logo", "banner", "gallery"]
    media_type: str
    original_filename: str
    byte_length: int
    url: str


class WebsiteVersionSummary(ApiModel):
    id: UUID
    version_number: int
    status: Literal["draft", "published", "archived"]
    created_at: datetime
    published_at: datetime | None


class WebsiteEditorState(ApiModel):
    id: UUID
    template_id: UUID
    status: Literal["draft", "published", "disabled"]
    draft_version_id: UUID | None
    published_version_id: UUID | None
    draft_content: WebsiteContent | None
    assets: list[WebsiteAssetResponse]
    versions: list[WebsiteVersionSummary]


class WebsiteEditorResponse(ApiModel):
    templates: list[WebsiteTemplateSummary]
    website: WebsiteEditorState | None
    company_name: str
    brand_primary_color: str | None
    brand_accent_color: str | None
    tenant_slug: str
    properties: list["PublicProperty"]


class WebsitePublishResponse(ApiModel):
    website_id: UUID
    version: WebsiteVersionSummary


class WebsiteRollbackRequest(ApiModel):
    version_id: UUID


class WebsiteContactRequest(ApiModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    subject: str | None = Field(default=None, max_length=200)
    message: str = Field(min_length=1, max_length=10000)

    @field_validator("name", "subject", "message")
    @classmethod
    def normalize_contact_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized and value is not None:
            raise ValueError("Contact form fields must not be blank.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_sender_email(cls, value: str) -> str:
        return normalize_email(value)


class WebsiteContactSubmissionResponse(ApiModel):
    id: UUID
    name: str
    email: str
    subject: str | None
    message: str
    submitted_at: datetime


class PublicRoomImage(ApiModel):
    url: str
    alt_text: str


class PublicRoomType(ApiModel):
    id: UUID
    name: str
    description: str | None
    base_occupancy: int
    max_occupancy: int
    room_count: int
    image_url: str | None
    image_alt_text: str | None
    images: list[PublicRoomImage] = Field(default_factory=list)


class PublicFacility(ApiModel):
    name: str
    description: str | None


class PublicProperty(ApiModel):
    id: UUID
    name: str
    address: str | None
    city: str | None
    region: str | None
    country_code: str | None
    image_url: str | None
    image_alt_text: str | None
    room_types: list[PublicRoomType]
    facilities: list[PublicFacility]


class PublicGalleryImage(ApiModel):
    url: str
    alt_text: str


class PublicWebsiteContent(ApiModel):
    hero_title: str
    hero_subtitle: str
    about_html: str
    contact_email: str | None
    contact_phone: str | None
    contact_address: str | None
    logo_url: str | None
    banner_url: str | None
    gallery: list[PublicGalleryImage]


class PublicWebsiteResponse(ApiModel):
    company_name: str
    brand_primary_color: str | None
    brand_accent_color: str | None
    template: WebsiteTemplateSummary
    content: PublicWebsiteContent
    properties: list[PublicProperty]


class PublicCompanyListing(ApiModel):
    tenant_slug: str
    company_name: str
    hero_title: str
    hero_subtitle: str
    brand_primary_color: str | None
    brand_accent_color: str | None


class PublicCompanyDirectoryResponse(ApiModel):
    items: list[PublicCompanyListing]


WebsiteEditorResponse.model_rebuild()
