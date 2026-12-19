from sqlalchemy.engine import make_url

from hotel_management.core.config import Settings
from scripts.reset_local_user_password import (
    LocalPasswordResetError,
    validate_local_reset_settings,
    validate_new_password,
)


def _local_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "development",
        "database_url": "postgresql+asyncpg://runtime:runtime@localhost/hotel_dev",
        "local_admin_database_url": "postgresql+asyncpg://admin:admin@localhost/hotel_dev",
        "local_password_reset_enabled": True,
    }
    values.update(overrides)
    return Settings(**values)


def test_local_reset_requires_explicit_development_opt_in() -> None:
    try:
        validate_local_reset_settings(_local_settings(local_password_reset_enabled=False))
    except LocalPasswordResetError as exc:
        assert "LOCAL_PASSWORD_RESET_ENABLED" in str(exc)
    else:
        raise AssertionError("Expected the local reset guard to reject a disabled setting.")


def test_local_reset_rejects_non_loopback_database_urls() -> None:
    settings = _local_settings(
        local_admin_database_url="postgresql+asyncpg://admin:admin@db.example.test/hotel_dev"
    )

    try:
        validate_local_reset_settings(settings)
    except LocalPasswordResetError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("Expected the local reset guard to reject a remote database.")


def test_local_reset_requires_admin_connection_to_same_database() -> None:
    settings = _local_settings(
        local_admin_database_url="postgresql+asyncpg://admin:admin@localhost/other_db"
    )

    try:
        validate_local_reset_settings(settings)
    except LocalPasswordResetError as exc:
        assert "same database" in str(exc)
    else:
        raise AssertionError("Expected the local reset guard to reject a different database.")


def test_local_reset_accepts_explicit_loopback_development_database() -> None:
    admin_url = validate_local_reset_settings(_local_settings())

    assert make_url(str(admin_url)).database == "hotel_dev"


def test_new_password_requires_minimum_length_and_matching_confirmation() -> None:
    for password, confirmation in (
        ("short", "short"),
        ("long-enough-password", "different-password"),
    ):
        try:
            validate_new_password(password, confirmation)
        except LocalPasswordResetError:
            continue
        raise AssertionError("Expected invalid password input to be rejected.")

    validate_new_password("long-enough-password", "long-enough-password")
