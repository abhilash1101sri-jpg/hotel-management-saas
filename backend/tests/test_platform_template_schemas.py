import pytest
from pydantic import ValidationError

from hotel_management.api.super_admin_template_schemas import WebsiteTemplateCreateRequest


def test_website_template_request_accepts_only_supported_configuration() -> None:
    request = WebsiteTemplateCreateRequest(
        code="  city-hotel ",
        name=" City Hotel ",
        templateSchema={
            "layout": "modern",
            "sections": ["hero", "rooms", "booking"],
        },
    )

    assert request.code == "city-hotel"
    assert request.name == "City Hotel"
    assert request.template_schema.layout == "modern"
    assert request.template_schema.sections == ["hero", "rooms", "booking"]


def test_website_template_request_accepts_resort_layout() -> None:
    request = WebsiteTemplateCreateRequest(
        code="luxury-resort",
        name="Luxury Resort",
        templateSchema={"layout": "resort", "sections": ["hero", "rooms", "booking"]},
    )

    assert request.template_schema.layout == "resort"


@pytest.mark.parametrize(
    "template_schema",
    [
        {"layout": "custom-html", "sections": ["hero"]},
        {"layout": "classic", "sections": ["hero", "hero"]},
        {"layout": "classic", "sections": ["custom-script"]},
        {"layout": "classic", "sections": []},
    ],
)
def test_website_template_rejects_unsupported_or_duplicate_sections(
    template_schema: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        WebsiteTemplateCreateRequest(
            code="hotel",
            name="Hotel",
            templateSchema=template_schema,
        )
