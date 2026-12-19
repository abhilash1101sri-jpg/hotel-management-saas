# Backend

FastAPI service using Python, Pydantic settings, SQLAlchemy 2.x async with asyncpg, and Alembic. It includes cookie-based authentication, tenant isolation, Super Admin APIs, and company administration APIs.

## Requirements

- Python 3.12+
- PostgreSQL 15+ when database access or migrations are needed

## Local setup

From `backend/` in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn hotel_management.main:app --app-dir src --reload
```

The API listens on `http://localhost:8000`; `GET /health` reports process health,
while `GET /ready` checks PostgreSQL connectivity and returns HTTP 503 when the
database is not configured or available.

Set `DATABASE_URL` in `.env` for database access. Use an async SQLAlchemy URL such as
`postgresql+asyncpg://USER:PASSWORD@localhost:5432/hotel_management`; replace the
placeholders locally and never commit real credentials. The application does not
connect to PostgreSQL on startup.

The API connects with the least-privilege `hotel_runtime` role. Set
`MIGRATION_DATABASE_URL` separately for Alembic using the `hotel_migrator` role.
Provision both roles as a database administrator with
`scripts/bootstrap_database_roles.sql`; configure credentials outside source
control. Run `python -m alembic upgrade head` as a controlled release step with
`MIGRATION_DATABASE_URL` set. The migration role must never be used by the API.

Tenant routes must use `get_tenant_database` and a tenant-scoped repository. The
dependency requires verified authentication state and an active membership for
`X-Tenant-ID`, then installs user and tenant context transaction-locally for the
whole request transaction. See [the tenant isolation design](../docs/tenant-isolation.md).

Company administration is exposed under `/api/v1/company-admin`: company
profile/branding; property create, list, edit, and activation; room-type and
room management; facility catalog and property assignments; and rate plans
with per-date rates. Company and tenant IDs are derived from verified request
context. Staff listing and adding existing accounts remains under
`/api/v1/tenants/members`. The Angular workspace uses permission checks for
each protected API operation; frontend route visibility is not an authorization
boundary.

The company website builder is under `/company/website` and
`/api/v1/company-admin/website`. It offers active versioned templates using the
Heritage, Professional, and Signature presentations, plus tenant-scoped drafts,
publish snapshots, version history/rollback, image uploads, and contact submissions.
Those display names map to stable layout identifiers for existing template data.
Public sites are served at `/{tenant-slug}/`; public content includes active
properties, room types, and assigned facilities. The backend sanitizes the About
rich text with an HTML allow-list and rejects all image types except PNG, JPEG,
and WebP (10 MB maximum). Templates are configuration-only; tenant-provided
scripts and arbitrary markup are never executed.

Set `AZURE_STORAGE_ACCOUNT_URL` to the Blob service URL and grant the App Service
managed identity the **Storage Blob Data Contributor** role. Provision the private
container named by `AZURE_STORAGE_CONTAINER` (defaults to `website-media`) as a
release prerequisite. `AZURE_STORAGE_CONNECTION_STRING` may be used for local
development; do not commit it. The API proxies media bytes so the container does
not need anonymous public access.

Set `CORS_ORIGINS` to a JSON array of explicit trusted origins, for example
`["http://localhost:4200"]`. Wildcard origins are rejected. Authentication
requires `ACCESS_TOKEN_SECRET` (at least 32 characters); use Key Vault in
production. Access tokens last five minutes by default. Refresh tokens are
opaque, rotated on refresh, and stored only as SHA-256 hashes. The API sets
HttpOnly access/refresh cookies and a readable double-submit CSRF cookie.

Forgot-password delivery requires `SMTP_HOST`, `SMTP_FROM_EMAIL`, and
`PASSWORD_RESET_URL` (plus SMTP credentials when required). Set the URL to the
frontend reset page, for example `http://localhost:4200/reset-password` in local
development; reset emails append the one-time token as a `token` query parameter.
Reset delivery errors are logged and surfaced as HTTP 503; no reset token is
returned by the API. When the frontend and API are on different subdomains, set
`COOKIE_DOMAIN` to their shared parent domain so the frontend can read the CSRF cookie.

For local account recovery only, `scripts/reset_local_user_password.py` provides
an operator-run reset utility. It requires `ENVIRONMENT=development`,
`LOCAL_PASSWORD_RESET_ENABLED=true`, and a separate `LOCAL_ADMIN_DATABASE_URL`
using a PostgreSQL superuser or `BYPASSRLS` role connected over loopback to the
same database as `DATABASE_URL`. The utility prompts for the email and new
password, stores only an Argon2id hash, invalidates existing reset/refresh
tokens, audits the action, and requires a password change at next login. Never
enable this utility or configure its privileged URL outside local development.
Run it from `backend/` with
`.\.venv\Scripts\python.exe scripts\reset_local_user_password.py`.

Existing users need an Argon2id `password_hash` and an active membership before
they can sign in. The current API supports login, refresh, logout, identity,
tenant selection, and password reset. Account provisioning and tenant creation
remain Super Admin workflows; authorized tenant administrators can list and add
existing accounts as company staff. See
[authentication details](../docs/authentication.md). Set
`APPLICATIONINSIGHTS_CONNECTION_STRING` to enable Azure Monitor OpenTelemetry.

Migration `0017_user_updated_at` grants `hotel_runtime` the
column-level permission needed to update `users.updated_at` alongside password
changes. Apply it as a controlled release step before deploying the matching API.

## Booking engine

Booking and availability endpoints are under `/api/v1/public/bookings/{tenant-slug}`
and `/api/v1/company-admin/bookings`. Public guests can search availability, create a
15-minute temporary hold, and confirm using the returned confirmation token. Company
staff can create admin, walk-in, and phone bookings, manage guests and promotions,
change permitted booking statuses, and review status history. Booking and offline
payment mutations require an `Idempotency-Key`.

The server prices each night from the rate calendar, applies an active property
promotion, then calculates the configured property percentage tax. Money uses
`Decimal`/PostgreSQL `NUMERIC`. Stays use `[check_in, check_out)` date ranges;
PostgreSQL's room-allocation exclusion constraint is the final protection against
overlapping allocations under concurrent requests. Availability is rechecked while
allocating, with row locks used to serialize competing room selection.

Guests can save an offline-payment preference with a booking. Online checkout remains
disabled until a payment provider is selected and integrated. Staff may record an
offline payment only after verifying the funds were received; pending bookings and
holds do not count as payments.

Expired holds are processed during booking and availability requests. To persist
expiry even when there is no guest traffic, schedule this one-shot command at a
regular interval (for example, once per minute) using the host's scheduler:

```powershell
.\.venv\Scripts\python.exe scripts\expire_booking_holds.py
```

The command uses the runtime database role and transaction-local tenant context,
processing each active tenant independently. Configure `DATABASE_URL` in the
scheduled process environment. No scheduler is provisioned by this repository.

## Front-desk operations

The company front desk is available at `/company/front-desk`; its API is under
`/api/v1/company-admin/front-desk`. It provides local-property-date arrival and
in-house guest lists, ready-room assignment, check-in/out, guest folios with
server-taxed additional charges, housekeeping queues and staff assignment, room
readiness, and maintenance work orders.

Check-in and checkout run in the authenticated tenant transaction and validate the
booking transition on the server. Checkout atomically records the checkout, releases
the allocation, marks the room `dirty`, and creates turnover housekeeping tasks.
Only completion of all active housekeeping tasks can set a room back to `ready`.
Booking availability and allocation both exclude rooms that are not housekeeping
ready. Maintenance orders take rooms out of service and prevent new allocations;
creating maintenance work against an in-house room is rejected.

Front-desk, housekeeping, and maintenance API operations use separate read/manage
permissions. Active team membership and the relevant housekeeping/maintenance
permission are required to assign a staff member. Mutations write tenant audit-log
entries with actor and state-change details. Guest-charge retries require an
`Idempotency-Key`; posted charges are not silently replaced.

Migration `0012_front_desk_operations` adds room readiness, tenant-RLS housekeeping
and maintenance records, and charge idempotency. Apply it as a controlled release
step using the migration role before deploying the corresponding API and frontend.

## Company and platform reports

Company reports are available under `/api/v1/company-admin/reports`. The
`/capabilities` endpoint returns only report types allowed by the caller's active
tenant role. Report requests require `fromDate`, `throughDate`, `limit`, and
`offset`; ranges are inclusive and limited to 366 days. All reports except
`property_comparison` also require a tenant-owned `propertyId`.

Daily and monthly booking counts use the booking creation timestamp converted to
the selected property's IANA timezone. Arrivals and departures use the property's
local stay dates. Occupancy counts confirmed and in-house room units against active
rooms, with stay intervals treated as `[check_in, check_out)`. Revenue and payment
dates use local property time; financial amounts remain grouped by currency.
Guest balances are as-of the inclusive through-date. Property comparisons keep
booking totals separated by currency.

Large exports are queued with `POST /api/v1/company-admin/reports/{report_type}/exports`.
Check job status at `/api/v1/company-admin/reports/exports/{job_id}` and download
only through its authenticated `/download` endpoint. Export files are private,
tenant-keyed Blob objects and expire after 24 hours; URLs are never exposed. Set
`AZURE_REPORT_CONTAINER` to a provisioned private container (defaults to
`company-reports`), and grant the App Service managed identity
**Storage Blob Data Contributor** on the storage account.

Migration `0014_reporting_notifications` creates the forced-RLS report-job and
notification-outbox tables and applies least-privilege grants to `hotel_runtime`
and `hotel_worker`. Migration `0018_notification_conflict` grants the runtime
role SELECT only on the outbox idempotency-key columns required by its `ON CONFLICT`
insert. Bootstrap the database roles before applying these migrations.

The transactional notification outbox sends booking confirmations/cancellations,
payment receipts, refund confirmations, and next-local-day arrival reminders through
the configured SMTP server. Event keys are unique per tenant, deliveries carry a
stable Message-ID, and transient errors retry with backoff up to five attempts.
Missing guest email addresses and terminal delivery failures are logged and retained
in the outbox for operator follow-up.

Run `scripts/process_background_tasks.py` as a recurring native App Service WebJob
(for example, once per minute) to process report exports, outbox mail, and local-time
arrival reminders; enable **Always On** so the schedule continues while the app is
idle. Configure `WORKER_DATABASE_URL` with the separate, non-owner,
non-`BYPASSRLS` `hotel_worker` role. Create that role by running
`scripts/bootstrap_database_roles.sql` as a PostgreSQL administrator before
migrations. The worker can enumerate active tenant IDs, but tenant-owned data remains
RLS-filtered after it installs each transaction-local tenant context. The worker
role must not be used by the API.

Super Admin `/api/v1/super-admin/reports/overview` includes company active and
suspended totals, subscription counts by status, and platform property/room/guest/
booking usage. Requests remain restricted to explicitly granted and audited
platform administrators.

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

PostgreSQL RLS integration tests additionally require a disposable PostgreSQL
15+ database with the migration applied and separate admin/runtime URLs:
`TEST_DATABASE_ADMIN_URL` and `TEST_DATABASE_RUNTIME_URL`. The CI pipeline
provisions these roles and runs the migrations before pytest. Do not substitute
SQLite for these tests.

Alembic is configured for async PostgreSQL. Tenant schema migrations require the separately configured `MIGRATION_DATABASE_URL`.
