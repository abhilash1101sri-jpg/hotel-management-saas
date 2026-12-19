from io import BytesIO
from random import Random
from uuid import UUID

import pytest
from PIL import Image
from pydantic import ValidationError

from hotel_management.api.website_builder import (
    MAX_IMAGE_BYTES,
    _detect_image_type,
    _reencode_image,
)
from hotel_management.api.website_builder_schemas import (
    WebsiteContactRequest,
    WebsiteContent,
)
from hotel_management.services.website_builder import public_asset_referenced


def test_website_content_sanitizes_rich_text_and_normalizes_contact_email() -> None:
    content = WebsiteContent(
        heroTitle="Harbor House",
        aboutHtml=(
            '<p onclick="alert(1)">Welcome <strong>home</strong>.</p>'
            '<script>alert("unsafe")</script>'
            '<a href="javascript:alert(1)">details</a>'
        ),
        contactEmail=" STAY@EXAMPLE.COM ",
    )

    assert "onclick" not in content.about_html
    assert "<script" not in content.about_html
    assert "javascript:" not in content.about_html
    assert "<strong>home</strong>" in content.about_html
    assert content.contact_email == "stay@example.com"


def test_website_content_rejects_blank_hero_and_oversized_gallery() -> None:
    with pytest.raises(ValidationError):
        WebsiteContent(heroTitle="  ")

    with pytest.raises(ValidationError):
        WebsiteContent(
            heroTitle="Harbor House",
            gallery=[
                {"assetId": "c77f7b19-bb89-4fd8-8185-7e442e1a195b", "altText": "Image"}
                for _ in range(21)
            ],
        )


def test_website_content_accepts_multiple_room_photos_and_rejects_duplicate_assignments() -> None:
    property_id = "c77f7b19-bb89-4fd8-8185-7e442e1a195b"
    room_type_id = "a22f7b19-bb89-4fd8-8185-7e442e1a195b"
    asset_id = "b22f7b19-bb89-4fd8-8185-7e442e1a195b"
    second_asset_id = "d22f7b19-bb89-4fd8-8185-7e442e1a195b"
    content = WebsiteContent(
        heroTitle="Harbor House",
        propertyImages=[{"propertyId": property_id, "assetId": asset_id}],
        roomImages=[
            {
                "propertyId": property_id,
                "roomTypeId": room_type_id,
                "assetId": asset_id,
                "altText": "Bedroom",
            },
            {
                "propertyId": property_id,
                "roomTypeId": room_type_id,
                "assetId": second_asset_id,
                "altText": "Sitting area",
            },
        ],
    )

    assert content.property_images[0].property_id == UUID(property_id)
    assert [image.room_type_id for image in content.room_images] == [
        UUID(room_type_id),
        UUID(room_type_id),
    ]

    with pytest.raises(ValidationError):
        WebsiteContent(
            heroTitle="Harbor House",
            propertyImages=[
                {"propertyId": property_id, "assetId": asset_id},
                {"propertyId": property_id, "assetId": second_asset_id},
            ],
        )

    with pytest.raises(ValidationError):
        WebsiteContent(
            heroTitle="Harbor House",
            roomImages=[
                {
                    "propertyId": property_id,
                    "roomTypeId": room_type_id,
                    "assetId": asset_id,
                },
                {
                    "propertyId": property_id,
                    "roomTypeId": room_type_id,
                    "assetId": asset_id,
                },
            ],
        )


def test_featured_property_and_room_photos_are_publicly_referenced() -> None:
    asset_id = "b22f7b19-bb89-4fd8-8185-7e442e1a195b"
    assert public_asset_referenced(
        {
            "property_images": [{"asset_id": asset_id}],
            "room_images": [],
        },
        UUID(asset_id),
    )


def test_contact_request_requires_valid_email_and_nonblank_message() -> None:
    request = WebsiteContactRequest(
        name=" Guest ",
        email=" GUEST@EXAMPLE.COM ",
        message=" Please share the check-in time. ",
    )

    assert request.name == "Guest"
    assert request.email == "guest@example.com"
    assert request.message == "Please share the check-in time."

    with pytest.raises(ValidationError):
        WebsiteContactRequest(name="Guest", email="invalid", message="Question")

    with pytest.raises(ValidationError):
        WebsiteContactRequest(name="Guest", email="guest@example.com", message=" ")


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\x89PNG\r\n\x1a\nimage", ("image/png", "png")),
        (b"\xff\xd8\xffimage", ("image/jpeg", "jpg")),
        (b"RIFF\x00\x00\x00\x00WEBPimage", ("image/webp", "webp")),
    ],
)
def test_image_upload_detects_only_supported_image_formats(
    data: bytes, expected: tuple[str, str]
) -> None:
    assert _detect_image_type(data) == expected


def test_image_upload_rejects_svg_and_unknown_payloads() -> None:
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        _detect_image_type(b"<svg><script>alert(1)</script></svg>")

    assert error.value.status_code == 415


def test_image_upload_keeps_jpeg_compressed_instead_of_expanding_to_png() -> None:
    image = Image.frombytes(
        "RGB",
        (2200, 1800),
        Random(42).randbytes(2200 * 1800 * 3),
    )
    source = BytesIO()
    image.save(source, format="JPEG", quality=30)
    uploaded = source.getvalue()
    assert len(uploaded) < MAX_IMAGE_BYTES

    processed, media_type, extension = _reencode_image(uploaded)

    assert len(processed) < MAX_IMAGE_BYTES
    assert (media_type, extension) == ("image/jpeg", "jpg")
    with Image.open(BytesIO(processed)) as result:
        assert result.format == "JPEG"
