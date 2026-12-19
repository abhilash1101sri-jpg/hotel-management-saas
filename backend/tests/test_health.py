import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from hotel_management.api import health
from hotel_management.core.config import Settings
from hotel_management.main import app, create_app


def get_response(application, path: str, *, method: str = "GET", **kwargs):
    async def send_request():
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send_request())


def test_health_endpoint_reports_process_health() -> None:
    response = get_response(app, "/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_returns_service_unavailable_without_database(
    monkeypatch,
) -> None:
    def missing_database():
        raise RuntimeError("DATABASE_URL must be set before using the database.")

    monkeypatch.setattr(health, "get_engine", missing_database)

    response = get_response(app, "/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is not ready."}


def test_readiness_endpoint_runs_database_probe(monkeypatch) -> None:
    class FakeConnection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def execute(self, statement):
            assert str(statement) == "SELECT 1"

    class FakeEngine:
        def connect(self):
            return FakeConnection()

    monkeypatch.setattr(health, "get_engine", FakeEngine)

    response = get_response(app, "/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_cors_preflight_allows_only_configured_frontend_origin() -> None:
    application = create_app(Settings(cors_origins=["https://frontend.example.com"]))

    allowed_response = get_response(
        application,
        "/health",
        headers={
            "Origin": "https://frontend.example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-tenant-id",
        },
        method="OPTIONS",
    )
    rejected_response = get_response(
        application,
        "/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
        method="OPTIONS",
    )

    assert allowed_response.status_code == 200
    assert allowed_response.headers["access-control-allow-origin"] == (
        "https://frontend.example.com"
    )
    allowed_headers = allowed_response.headers["access-control-allow-headers"].casefold()
    assert "x-tenant-id" in allowed_headers
    assert rejected_response.status_code == 400
    assert "access-control-allow-origin" not in rejected_response.headers


def test_settings_reject_wildcard_cors_origin() -> None:
    with pytest.raises(ValidationError):
        Settings(cors_origins=["*"])


def test_settings_reject_shared_runtime_and_migration_database_role() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://hotel_runtime:secret@localhost/app",
        migration_database_url="postgresql+asyncpg://hotel_runtime:secret@localhost/app",
    )

    with pytest.raises(RuntimeError, match="must use separate roles"):
        settings.ensure_separate_database_roles()
