# Tenant isolation implementation

## Status and scope

The backend schema includes the identity/tenant boundary and tenant-owned
company, property, inventory, booking, finance, and website tables. Company
administration uses the existing `companies`, `properties`, `room_types`,
`rooms`, `facilities`, `property_facilities`, `room_rate_plans`, and
`room_rate_calendar` tables. Migration 0009 adds company branding and local
check-in/check-out times. All tenant-owned records remain protected by forced
RLS and explicit tenant-aware relationships.

The current approved model is one company per tenant. A user can join multiple
companies through separate active membership rows in separate tenants.
Protected API routes use the verified user and selected-tenant claim from the
signed access cookie; the tenant dependencies return 401 if the access token is
missing or invalid.

## Request data path

Use `get_tenant_database` for ordinary tenant routes and obtain repositories from
that dependency. It requires `X-Tenant-ID` as an untrusted tenant selection, then:

1. Verifies the short-lived access JWT and reads the user ID and selected tenant.
2. Begins one database transaction and sets `app.user_id` with PostgreSQL
   transaction-local `set_config`.
3. Checks for an active membership matching both that user and the selected
   tenant. Membership rows have a self-read RLS policy so a user can resolve
   their own memberships before a tenant is selected.
4. Sets `app.tenant_id` transaction-locally only after the active membership
   check succeeds.
5. Yields a `TenantDatabase` scoped to the verified context. The transaction
   remains open through the endpoint and commits or rolls back before the
   connection is returned to the pool.

The request header never authorizes access by itself; if supplied, it must match
the signed tenant claim. Do not query or mutate tenant rows outside this
transaction scope. Repositories also add an explicit
`tenant_id` predicate and reject inserts whose tenant differs from the verified
context; RLS independently enforces the same boundary.

## PostgreSQL policies and constraints

Tenant tables enable and force RLS. Their `USING` and `WITH CHECK` clauses compare
the row tenant to `NULLIF(current_setting('app.tenant_id', true), '')::uuid`.
Unset context evaluates to null and therefore reveals no tenant rows and rejects
tenant inserts. `tenants` applies the same policy to its `id` column.

`users` and `platform_admin_grants` are global identity tables, not tenant-owned
tables. Authentication migration 0002 disables RLS on `users` because login
must locate an account before its user ID is known. The application queries
users only by normalized email for login/reset and by ID after token
verification; runtime can select identity columns and update only
`password_hash`. Keep this access inside the authentication service and never
expose arbitrary user listing. `platform_admin_grants` remains self-read-only.
`user_memberships` permits self-read plus the separately authorized
tenant-administration policies installed by migration 0004. Migration 0021 adds
a tenant-scoped read policy for active, non-owner members whose tenant-local
roles include housekeeping or maintenance task permissions, and only when the
current user has a corresponding manager permission. This lets operational
managers resolve assignees without relaxing tenant boundaries. Membership
changes remain permission-checked with `tenant.memberships.manage`.

Authentication uses Argon2id password hashes, five-minute access JWTs, opaque
rotating refresh tokens whose hashes are stored in PostgreSQL, and a
double-submit CSRF token for cookie-authenticated mutations. The access cookie
is HttpOnly; only the CSRF cookie is readable by the frontend. Password-reset
tokens are random, hashed at rest, expire after 30 minutes, and are single-use.
The authentication schema and RLS-protected RBAC tables are added by migration
0002.

`bookings` references both properties and guests using composite foreign keys
that include `tenant_id`. Companies/properties and membership/company references
are tenant-aware too. This rejects cross-tenant references even where PostgreSQL
foreign-key checks can observe rows hidden by RLS. Tenant-local uniqueness uses
`(tenant_id, value)` keys. New tenant tables must include a non-null `tenant_id`,
`UNIQUE (tenant_id, id)` when they are referenced, tenant-aware unique keys and
composite foreign keys, explicit RLS policies, indexes for FK/query paths, and
integration coverage before runtime grants are added.

Company-admin APIs obtain the company ID from the verified membership context;
requests cannot supply `tenant_id` or `company_id`. Property records are filtered
by both the active tenant and that company. Room-type and room operations scope
queries to the same property and tenant, and the room-to-room-type composite
foreign key prevents cross-tenant or cross-property references independently
of application checks. Property time zones are validated as IANA names and
check-in/check-out values are stored as local `TIME` values. Room capacity is
maintained on the room type (`base_occupancy` and `max_occupancy`).

Company profile and branding changes, property changes, room inventory,
facility assignments, and rate-calendar updates require the corresponding RBAC
permission. Migration 0009 adds profile/facility/rate permission codes and
backfills these grants to existing system tenant-owner roles. New tenant owners
receive the full permission catalog at provisioning; staff remain least
privileged. Mutations also use the existing origin and double-submit CSRF
checks and write tenant audit events.

## Runtime, migration, and platform access

Provision roles with
[`backend/scripts/bootstrap_database_roles.sql`](../backend/scripts/bootstrap_database_roles.sql)
as a PostgreSQL administrator:

- `hotel_runtime` is a login role with `NOBYPASSRLS`, no superuser/DDL/role
  privileges, and is not the owner of application tables. It receives only
  explicit table grants from migrations.
- `hotel_migrator` is a distinct login used only by Alembic. Migrations own the
  created objects; this role is privileged for schema changes and must not be
  used by the running API.
- Set credentials through the deployment's secret/managed-identity mechanism;
  the role script contains no passwords. Do not run Alembic during API startup.

Set `DATABASE_URL` to the runtime role and `MIGRATION_DATABASE_URL` to the
migration role. The migration enables and forces RLS before granting runtime
access. It does not create database roles; role provisioning is an operational
step performed first.

Super Admin access uses `get_super_admin_tenant_database`, not a broad RLS bypass.
The dependency requires a verified user, an active platform-admin grant, a target
tenant, and a non-empty reason. It commits an audit record for the target tenant
before opening the data-access transaction, rechecks the grant, and then accesses
only that tenant using the same RLS context as ordinary routes. Missing audit
recording or authorization fails closed. Platform grant changes are not exposed
to the runtime role.

RLS with a custom transaction setting protects against missing filters and
ordinary application query mistakes; it is defense in depth, not a boundary
against arbitrary SQL execution under a compromised application credential.
Parameterized SQL, least-privilege runtime grants, verified membership, and
audited privileged access remain required.

## PostgreSQL integration tests

`backend/tests/test_tenant_isolation_postgres.py` uses separate admin and runtime
connections. It tests cross-tenant read/update/delete denial, tenant-aware
booking and room-type references, missing-context behavior, active membership
enforcement, Super Admin audit-before-read behavior, runtime role attributes,
and reuse of the same pooled PostgreSQL backend connection without
tenant-context leakage. These tests fail if their PostgreSQL URLs are not
configured; SQLite is not used.

The Azure Pipelines backend CI starts a native PostgreSQL service, provisions
ephemeral test roles and a database, applies Alembic using the migration URL,
then runs the suite using the admin fixture URL and runtime URL.
