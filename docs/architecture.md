# Foundation architecture

## Application shape

The frontend and backend are independently buildable applications. The backend is a modular monolith: HTTP routes remain thin, application rules live in services, and persistence access is isolated in repositories.

## Frontend

The Angular 21 application uses standalone components, strict TypeScript and lazy-loaded routes. Shared infrastructure and future application areas should be introduced only as their requirements are approved. Frontend configuration must contain public settings only; secrets belong on the server or in Azure Key Vault.

## Backend and persistence

FastAPI exposes process and database readiness endpoints. Pydantic Settings reads environment configuration. SQLAlchemy 2.x async sessions use asyncpg, and Alembic is configured for async PostgreSQL migrations. Tenant-owned hotel, website, media-metadata, and contact-submission records use tenant-aware keys and RLS.

The public website builder stores immutable draft/published snapshots in PostgreSQL,
uses one tenant-slug website per company, and offers active versioned templates
with Heritage, Professional, and Signature presentations through a shared Angular
renderer. These display names map to stable layout identifiers for existing
templates. Rich text is allow-list sanitized on the backend; the frontend never
evaluates tenant-supplied scripts or template-provided markup.
Image bytes stay in a private Azure Blob container and are served through
tenant-scoped API routes. Configure `AZURE_STORAGE_ACCOUNT_URL` and grant the App
Service managed identity Blob Data Contributor on the storage account; a storage
connection string is supported for local development only. Website media content
is limited to PNG, JPEG, and WebP files up to 10 MB.

## Security boundaries before business features

Authentication endpoints and token verification are not implemented. Tenant context and membership validation are provided as FastAPI dependencies for authenticated routes; the authentication layer must populate `request.state.user_id` only after verifying the principal. Tenant context is transaction-local, repositories filter by tenant, and PostgreSQL RLS applies to the initial tenant-owned tables. PostgreSQL integration tests exercise cross-tenant denial and pooled-connection context reset. Runtime database credentials must use `hotel_runtime`, which does not own protected tables and does not have `BYPASSRLS`; Alembic uses separate `hotel_migrator` credentials.

`GET /health` reports that the API process responds. `GET /ready` checks PostgreSQL
connectivity using `SELECT 1` and returns HTTP 503 when the database is unavailable.

## Hosting direction

The production hosting model uses native Linux Azure App Service runtimes: Node.js
22 serves the Angular static build with SPA fallback and environment-specific runtime
API configuration; Python 3.12 runs FastAPI. Azure Database for PostgreSQL, Blob
Storage, Key Vault, and Application Insights are configured per environment.
Azure DevOps release pipelines build once and promote the same immutable artifact
through Dev, QA, UAT, Preprod, and Production. Main-branch runs deploy to Dev only.
No Azure resources are provisioned automatically; see
[the manual setup checklist](../.azure/pipeline-setup.md).
