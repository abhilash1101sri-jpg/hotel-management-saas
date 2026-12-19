# Initial PostgreSQL database design

**Status: approved for implementation.** This document is the approved baseline
for the initial PostgreSQL schema. Alembic migrations are being added in
separate, reviewable revisions; they do not imply that production databases have
been migrated.

## 1. Scope and design decisions

- Target PostgreSQL 15+, consistent with the backend baseline.
- Use `UUID` primary keys, generated with `gen_random_uuid()`. IDs are not a
  substitute for tenant authorization.
- A **tenant** is the security, data-isolation, and subscription boundary. For the
  initial product, each tenant has exactly one **company** profile. Keep the two
  records separate so tenant lifecycle and company business details can evolve
  independently. A later many-companies-per-tenant requirement would require
  relaxing this 1:1 constraint and revisiting membership/property ownership.
- A **user** is a platform identity and may be a member of multiple tenants.
  Membership, not a browser-supplied tenant ID, grants company access.
- Every tenant-owned row stores `tenant_id`. Tenant-owned references use composite
  foreign keys so an accidental cross-tenant reference is rejected by PostgreSQL.
- Global catalog records (`permissions`, `subscription_plans`,
  `website_templates`) are not tenant-owned. Roles are tenant-scoped; platform
  access is represented by explicit, audited `platform_admin_grants`, not a
  tenant role or an RLS bypass.
- Use `DATE` for hotel stays and `TIMESTAMPTZ` for event timestamps. Store an IANA
  time-zone identifier on each property.
- Use `NUMERIC(12,2)` and an ISO 4217 `CHAR(3)` currency code for monetary amounts.
  Do not use floating-point types for money.
- Use application services and explicit transactions for business invariants.
  Constraints below are the final defense against invalid concurrent writes.

## 2. ER diagram

The diagram omits many-to-one audit-actor links and some optional references to
stay legible. `tenant_id` is present on every tenant-owned entity in this diagram.

```mermaid
erDiagram
    TENANTS ||--|| COMPANIES : profiles
    TENANTS ||--o{ USER_MEMBERSHIPS : grants
    USERS ||--o{ USER_MEMBERSHIPS : joins
    TENANTS ||--o{ PROPERTIES : owns
    COMPANIES ||--o{ PROPERTIES : operates
    TENANTS ||--o{ ROLES : defines
    ROLES ||--o{ USER_ROLES : assigned
    USERS ||--o{ USER_ROLES : receives
    ROLES ||--o{ ROLE_PERMISSIONS : contains
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : grants
    USERS ||--o{ REFRESH_TOKENS : authenticates
    TENANTS ||--o{ SUBSCRIPTIONS : subscribes
    SUBSCRIPTION_PLANS ||--o{ SUBSCRIPTIONS : prices
    PROPERTIES ||--o{ ROOM_TYPES : offers
    ROOM_TYPES ||--o{ ROOMS : classifies
    PROPERTIES ||--o{ PROPERTY_FACILITIES : provides
    FACILITIES ||--o{ PROPERTY_FACILITIES : listed
    ROOM_TYPES ||--o{ ROOM_RATE_PLANS : prices
    ROOM_RATE_PLANS ||--o{ ROOM_RATE_CALENDAR : calendars
    GUESTS ||--o{ BOOKINGS : makes
    PROPERTIES ||--o{ BOOKINGS : hosts
    BOOKINGS ||--|{ BOOKING_ROOMS : requests
    BOOKING_ROOMS ||--o{ ROOM_ALLOCATIONS : assigned
    ROOMS ||--o{ ROOM_ALLOCATIONS : occupied
    BOOKINGS ||--o{ BOOKING_STATUS_HISTORY : history
    BOOKING_ROOMS ||--o{ CHECKIN_RECORDS : checked_in
    BOOKING_ROOMS ||--o{ CHECKOUT_RECORDS : checked_out
    BOOKINGS ||--o{ GUEST_CHARGES : incurs
    BOOKINGS ||--o{ PAYMENTS : paid_by
    PAYMENTS ||--o{ REFUNDS : reversed_by
    GUESTS ||--o{ INVOICES : billed
    INVOICES ||--o{ INVOICE_ITEMS : itemizes
    EXPENSE_CATEGORIES ||--o{ EXPENSES : categorizes
    TENANTS ||--o{ TENANT_WEBSITES : publishes
    WEBSITE_TEMPLATES ||--o{ TENANT_WEBSITES : themes
    TENANT_WEBSITES ||--o{ WEBSITE_VERSIONS : versions
    WEBSITE_VERSIONS ||--o{ WEBSITE_MEDIA : uses
```

`USER_MEMBERSHIPS` also references `COMPANIES` (the company profile for its
tenant). `SUBSCRIPTIONS` references a tenant and plan. Finance records can
optionally reference a booking or property as described in the data dictionary.
`AUDIT_LOGS` references a tenant when the event is tenant-scoped and a user when
there is an authenticated human actor.

## 3. Relationship and ownership rules

1. **Tenant/company:** one tenant has one company profile; a company profile has
   one tenant. Properties belong to both the tenant and its company.
2. **Identity and membership:** users are global identities. A user can join
   multiple tenants. `user_memberships` is the authorization link and carries the
   company context; tenant roles are granted only to active members.
3. **RBAC:** tenant-scoped roles contain permissions through `role_permissions`;
   active tenant members receive roles through `user_roles`. Permissions are
   global definitions. Platform access uses `platform_admin_grants` and the
   separately audited platform-access path; it does not use tenant roles.
4. **Subscription:** a tenant can have multiple historical subscriptions, but at
   most one subscription in a billable/current state. Plans are global and
   versioned or changed by creating a new plan rather than rewriting historic
   pricing terms.
5. **Inventory:** a property contains room types and rooms. Each room belongs to a
   room type in the same property. Facilities are tenant-managed catalog entries;
   `property_facilities` is the many-to-many link between them and properties.
6. **Rates:** each room rate plan applies to one room type; calendar rows provide
   a date-specific amount and currency for that plan.
7. **Booking:** a booking belongs to one property and guest. It contains one or
   more `booking_rooms`; each line captures the requested room type and a
   rate/tax/discount snapshot. A line may have multiple historical allocation
   rows, but at most one active allocation at a time.
8. **Stay operations:** status changes append to `booking_status_history`.
   Check-in and checkout records reference a booking room, so a group booking can
   record arrival/departure per room.
9. **Finance:** guest charges and payments can optionally reference a booking.
   Refunds always reference a payment. An invoice belongs to a guest and can
   optionally reference a booking; invoice items belong to an invoice and may
   trace to a guest charge. Expenses belong to a property and category.
10. **Website:** a tenant website uses a global versioned template and owns
    immutable configuration versions. Media records point to a website version
    and an opaque Azure Blob object key, never a public storage credential.

## 4. Keys, constraints, and indexes

### 4.1 Key convention

- Every entity has `id UUID PRIMARY KEY`.
- Every tenant-owned entity has `tenant_id UUID NOT NULL REFERENCES tenants(id)`.
- Add `UNIQUE (tenant_id, id)` to tenant-owned parent tables. Although `id` is
  globally unique, this key is required as the target of tenant-aware composite
  foreign keys.
- Child-to-parent tenant references use
  `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent(tenant_id, id)`.
- Where multiple relationships must agree on property or room type, include those
  values in both the referenced unique key and composite foreign key.
- Use `ON DELETE RESTRICT` for business and financial records. Prefer explicit
  deactivation/retention over cascading deletion. A tenant purge, if legally
  permitted, is a controlled administrative workflow.

### 4.2 Tenant-aware unique constraints

The following are proposed unique keys (in addition to primary keys):

| Table | Unique key |
|---|---|
| `companies` | `tenant_id`; also `(tenant_id, id)` |
| `user_memberships` | `(tenant_id, user_id)`; company is fixed 1:1 for the initial design |
| `roles` | `(tenant_id, code)`; also `(tenant_id, id)` |
| `permissions` | `code` |
| `user_roles` | `(tenant_id, user_id, role_id)` |
| `role_permissions` | `(tenant_id, role_id, permission_id)` |
| `refresh_tokens` | `token_hash`; optionally `(user_id, token_family_id, token_hash)` |
| `subscription_plans` | `(code, version)` |
| `subscriptions` | `(tenant_id, id)`; partial unique `(tenant_id)` for states classified as current |
| `properties` | `(tenant_id, slug)`; `(tenant_id, id)` |
| `room_types` | `(tenant_id, property_id, code)`; `(tenant_id, id)` |
| `rooms` | `(tenant_id, property_id, room_number)`; `(tenant_id, id)` |
| `facilities` | `(tenant_id, code)`; `(tenant_id, id)` |
| `property_facilities` | `(tenant_id, property_id, facility_id)` |
| `room_rate_plans` | `(tenant_id, room_type_id, code)`; `(tenant_id, id)` |
| `room_rate_calendar` | `(tenant_id, room_rate_plan_id, stay_date)` |
| `guests` | `(tenant_id, id)`; optional `(tenant_id, normalized_email)` when email is supplied |
| `bookings` | `(tenant_id, booking_code)`; `(tenant_id, id)` |
| `booking_rooms` | `(tenant_id, id)` |
| `room_allocations` | `(tenant_id, id)`; partial unique `(tenant_id, booking_room_id)` for active allocations |
| `booking_status_history` | `(tenant_id, booking_id, sequence_no)` |
| `checkin_records`, `checkout_records` | `(tenant_id, booking_room_id)` if only one record per booking-room is permitted |
| `guest_charges` | `(tenant_id, charge_code)` when an externally visible code is used |
| `payments` | `(tenant_id, provider, provider_reference)` when provider reference is present; `(tenant_id, idempotency_key)` when supplied |
| `refunds` | `(tenant_id, provider, provider_reference)` when provider reference is present |
| `invoices` | `(tenant_id, invoice_number)` |
| `invoice_items` | `(tenant_id, id)` |
| `expense_categories` | `(tenant_id, code)` |
| `expenses` | `(tenant_id, id)` |
| `website_templates` | `(code, version)` |
| `tenant_websites` | `(tenant_id, id)`; `(tenant_id, domain)` where domain is assigned |
| `website_versions` | `(tenant_id, website_id, version_number)`; `(tenant_id, website_id, id)` |
| `website_media` | `(tenant_id, website_version_id, blob_key)` |

PostgreSQL 15+ is the target. Tenant-scoped role keys always include a non-null
`tenant_id`; platform administrator grants are maintained separately.

### 4.3 Composite foreign keys

These are required for tenant consistency, not optional optimizations:

- Declare the corresponding referenced unique keys explicitly:
  `room_types(tenant_id, property_id, id)`,
  `rooms(tenant_id, property_id, id)`, and
  `rooms(tenant_id, property_id, id, room_type_id)`,
  `booking_rooms(tenant_id, id, property_id, room_type_id)`, and
  `bookings(tenant_id, id, property_id)`.
- `user_memberships(tenant_id, company_id)` →
  `companies(tenant_id, id)`.
- Tenant-scoped `user_roles(tenant_id, role_id)` →
  `roles(tenant_id, id)`; additionally link `(tenant_id, user_id)` to an active
  membership. Platform role assignments use a separate explicitly privileged
  path because their `tenant_id` is null.
- Tenant-scoped `subscriptions(tenant_id, plan_id)` → plan is a global catalog,
  so `plan_id` references `subscription_plans(id)`; tenant row still references
  its tenant.
- `properties(tenant_id, company_id)` → `companies(tenant_id, id)`.
- `room_types(tenant_id, property_id)` → `properties(tenant_id, id)`.
- `rooms(tenant_id, property_id, room_type_id)` →
  `room_types(tenant_id, property_id, id)`; define that unique target on
  `room_types`.
- `property_facilities(tenant_id, property_id)` and
  `(tenant_id, facility_id)` → their respective `(tenant_id, id)` keys.
- `room_rate_plans(tenant_id, room_type_id)` → `room_types(tenant_id, id)`;
  `room_rate_calendar(tenant_id, room_rate_plan_id)` →
  `room_rate_plans(tenant_id, id)`.
- `bookings(tenant_id, property_id)` → `properties(tenant_id, id)` and
  `(tenant_id, guest_id)` → `guests(tenant_id, id)`.
- `booking_rooms(tenant_id, booking_id, property_id)` → booking's matching
  `(tenant_id, id, property_id)` unique key; its
  `(tenant_id, property_id, room_type_id)` must reference the room type in that
  property.
- `room_allocations(tenant_id, booking_room_id)` →
  `booking_rooms(tenant_id, id, property_id, room_type_id)` and
  `(tenant_id, property_id, room_id, room_type_id)` →
  `rooms(tenant_id, property_id, id, room_type_id)`. This ensures the allocated
  room matches the booked property's inventory and requested room type.
- Booking history/check-in/checkout, guest charges, payments, invoices, invoice
  items, expenses, website versions, and media must reference tenant-owned
  parents with `(tenant_id, parent_id)` composite keys.
- `tenant_websites(tenant_id, current_published_version_id)` must reference a
  version from the same website, using a composite key. Because the version also
  references its website, create the circular reference as a deferred constraint
  or add the pointer constraint after both tables exist.

All simple `user_id` references to global `users` and references to global
catalogs use ordinary foreign keys. A composite FK does not replace checking
that a referenced membership is active; that remains a service authorization
check, enforced on every request.

### 4.4 Recommended indexes

Create indexes for every referencing FK column set that is not already the
leading columns of a unique/index key. In particular:

- `user_memberships(tenant_id, user_id, status)`;
  `user_memberships(user_id, status)` for identity-to-tenant listing.
- `user_roles(tenant_id, user_id)` and `role_permissions(permission_id)`.
- `refresh_tokens(user_id, expires_at)` and partial index for unrevoked tokens.
- `subscriptions(tenant_id, status, current_period_end)`; partial unique index
  for one current subscription per tenant.
- `properties(tenant_id, status)`, `rooms(tenant_id, property_id, status)`,
  `room_types(tenant_id, property_id)`.
- `room_rate_calendar(tenant_id, room_rate_plan_id, stay_date)` (unique index).
- `guests(tenant_id, normalized_email)` when guest lookup by email is common.
- `bookings(tenant_id, property_id, check_in, check_out)` and
  `(tenant_id, guest_id, created_at DESC)`;
  partial `(tenant_id, property_id, status, check_in)` for active booking queues.
- GiST exclusion index for active room allocations (see concurrency section);
  `room_allocations(tenant_id, booking_room_id)` for allocation history.
- `booking_status_history(tenant_id, booking_id, sequence_no DESC)`.
- `guest_charges(tenant_id, booking_id, occurred_at DESC)`;
  `payments(tenant_id, booking_id, created_at DESC)` and
  `refunds(tenant_id, payment_id, created_at DESC)`.
- `invoices(tenant_id, guest_id, issued_at DESC)` and
  `invoice_items(tenant_id, invoice_id)`.
- `expenses(tenant_id, property_id, expense_date DESC)` and
  `(tenant_id, category_id, expense_date DESC)`.
- `audit_logs(tenant_id, occurred_at DESC)` and
  `(tenant_id, entity_type, entity_id, occurred_at DESC)`. Consider time
  partitioning only after retention and volume are known.
- `tenant_websites(tenant_id, domain)`; `website_versions(tenant_id, website_id,
  status, version_number DESC)`; `website_media(tenant_id, website_version_id)`.

Avoid redundant indexes where a unique or exclusion constraint already provides
the required access path. Validate production index choices with representative
queries and `EXPLAIN (ANALYZE, BUFFERS)`.

## 5. Audit columns and record lifecycle

For **mutable business tables**, require:

```text
created_at           TIMESTAMPTZ NOT NULL DEFAULT transaction_timestamp()
updated_at           TIMESTAMPTZ NOT NULL DEFAULT transaction_timestamp()
created_by_user_id   UUID NULL REFERENCES users(id)
updated_by_user_id   UUID NULL REFERENCES users(id)
```

Set actor IDs from verified request context; `NULL` is allowed only for explicitly
identified system/bootstrap operations. Maintain `updated_at` in application
service code or a consistent database trigger (choose one mechanism before
implementation; never rely on clients to supply audit values).

Append-only/event or immutable tables use `created_at` (or `occurred_at`) and
`actor_user_id` rather than `updated_at`: `audit_logs`,
`booking_status_history`, `checkin_records`, `checkout_records`, payment/refund
provider events if persisted, and published `website_versions`. Avoid updating or
deleting posted charges, payments, refunds, invoices, and invoice items; use
reversal/adjustment records for financial corrections. Do not cascade-delete
audit history.

`audit_logs` captures tenant-scoped events and requires a `tenant_id`.
`security_audit_logs` captures global authentication/security events. Platform
access to a tenant is recorded as a tenant audit event before that access is
granted. Do not log secrets, access tokens, payment-card data, or unnecessary
personal data.

## 6. Row-Level Security (RLS)

Enable and **force** RLS on tenant-owned tables. This includes:

`companies`, `user_memberships`, tenant-scoped `roles` and `user_roles`,
`subscriptions`, `properties`, `room_types`, `rooms`, `facilities`,
`property_facilities`, `room_rate_plans`, `room_rate_calendar`, `guests`,
`bookings`, `booking_rooms`, `room_allocations`, `booking_status_history`,
`checkin_records`, `checkout_records`, `guest_charges`, `payments`, `refunds`,
`invoices`, `invoice_items`, `expenses`, `expense_categories`, `tenant_websites`,
`website_versions`, `website_media`, plus tenant-scoped `audit_logs`.

`tenants` itself also needs RLS. `tenant_websites`/versions must not rely only on
unpredictable IDs or frontend routing for isolation.

Policies should compare each row's `tenant_id` against a transaction-local
PostgreSQL setting set only after verifying membership, for example
`current_setting('app.tenant_id', true)`. Set it with `SET LOCAL` (or equivalent
transaction-local `set_config`) inside the request transaction; never use a
session-level setting with a pooled connection. Repository queries must still
filter by tenant. Test that pooled connections do not retain tenant context.

The runtime DB role must not own protected tables and must not have
`BYPASSRLS`. Use a separate migration/owner role. RLS is defense in depth, not a
replacement for authorization and composite FKs.

Global identity/catalog tables (`users`, `permissions`, `subscription_plans`,
`website_templates`, `security_audit_logs`) do not have a tenant column and are
not tenant-RLS tables.
Restrict them with ordinary least-privilege grants; protect `users` and
`refresh_tokens` with user-scoped access policies or carefully isolated auth
repositories, since they contain identity/security data.

`audit_logs` needs two explicit access modes: tenant-scoped reads/writes for
tenant events, and a privileged, audited platform route for platform events.
Do not grant all tenants or a generic super-admin bypass through an unreviewed
RLS policy. Super Admin access must be explicit, least-privileged, and audited.

## 7. Booking concurrency and inventory

Room stays are half-open intervals `[check_in, check_out)`: checkout on a date does
not conflict with a new check-in on that same date. Require `check_out > check_in`.
Each `room_allocations` row stores the date range (or derives it from its booking
room) and an allocation status.

For physical-room inventory, install PostgreSQL's `btree_gist` extension and add a
partial exclusion constraint conceptually equivalent to:

```sql
EXCLUDE USING gist (
    tenant_id WITH =,
    room_id WITH =,
    stay WITH &&
)
WHERE (status IN ('held', 'confirmed', 'checked_in'));
```

Here `stay` is a `daterange(check_in, check_out, '[)')`. This prevents two
concurrent transactions from holding the same room for overlapping active dates;
one conflicting insert/update fails at the database. Also enforce at most one
active allocation per `(tenant_id, booking_room_id)`. Check `room_id` and booking
room's property/type consistency with composite foreign keys.

Create a hold and its allocation in one transaction. Give holds a
`hold_expires_at`; an expiry worker must atomically change expired holds to an
inactive status. A partial index predicate cannot safely use `now()` to make an
expired hold disappear, so expiry must be an explicit state transition. On
allocation conflict, return a domain-level unavailable response; do not silently
retry as success. Use a short transaction and optionally lock candidate room rows
with `SELECT ... FOR UPDATE SKIP LOCKED` to reduce contention, while keeping the
exclusion constraint as the correctness guarantee.

This design allocates a specific room when inventory is committed. If the product
must accept room-type-only reservations without an assigned room (overbooking or
allocation at later check-in), add a per-room-type/per-date inventory ledger and
serialize updates to it; the physical-room exclusion constraint alone cannot
protect unassigned inventory.

## 8. Data dictionary

`id`, `tenant_id`, common audit fields, and standard foreign-key behavior follow
the conventions above. **T** marks tenant-owned tables. The following type
conventions apply to every table below:

- `id` and all `*_id` columns are `UUID`; IDs that reference a table are foreign
  keys unless explicitly described as external identifiers.
- `*_at` timestamps are `TIMESTAMPTZ`; `*_date` and `stay_date` are `DATE`.
  `created_at`/`updated_at` default to `transaction_timestamp()`.
- Codes, names, descriptions, status/scope/action/type/source labels, slugs,
  email/phone/address text, references, and request IDs use `TEXT` unless a
  specific type is shown. Email addresses are normalized to lowercase by the
  application before storage.
- Counts, floors/line numbers, version/sequence values use `SMALLINT` when a
  small bounded count is sufficient, otherwise `INTEGER`; byte lengths use
  `BIGINT`. Boolean flags use `BOOLEAN`.
- Monetary values use `NUMERIC(12,2)`, quantities use `NUMERIC(10,3)`, and
  currency uses `CHAR(3)`. JSON structures use `JSONB`.
- A column is `NOT NULL` unless marked nullable (`NULL`) or the table description
  states otherwise. The table rows give each entity's complete proposed columns;
  common audit-column types are listed in section 5.

### Platform, identity, authorization, and subscription

| Table | Columns and meaning |
|---|---|
| `tenants` (T root) | `id UUID PK`; `slug TEXT NOT NULL`; `status TEXT NOT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Tenant identity/status and isolation root. `slug` is globally unique. |
| `companies` (T) | `id`; `tenant_id NOT NULL UNIQUE`; `legal_name TEXT NOT NULL`; `display_name TEXT NOT NULL`; `tax_identifier TEXT NULL`; `billing_email CITEXT NULL`; common audit fields. One company profile for the tenant. |
| `users` (global) | `id`; `normalized_email VARCHAR(320) NOT NULL UNIQUE`; `password_hash VARCHAR(255) NULL`; `display_name VARCHAR(200) NOT NULL`; `status VARCHAR(20) NOT NULL`; `email_verified_at TIMESTAMPTZ NULL`; `created_at`, `updated_at`. Never expose password hash. |
| `user_memberships` (T) | `id`; `tenant_id`; `company_id NOT NULL`; `user_id NOT NULL`; `status TEXT NOT NULL`; `joined_at TIMESTAMPTZ NULL`; `invited_by_user_id UUID NULL`; common audit fields. Unique `(tenant_id,user_id)` for current 1:1 company/tenant design. |
| `roles` (T) | `id`; `tenant_id`; `code VARCHAR(100) NOT NULL`; `name VARCHAR(200) NOT NULL`; `scope TEXT NOT NULL` (currently `tenant` only); `is_system BOOLEAN NOT NULL`; common audit fields. Unique `(tenant_id,code)`. |
| `permissions` (global) | `id`; `code VARCHAR(120) NOT NULL UNIQUE`; `description VARCHAR(250) NOT NULL`; `module TEXT NOT NULL`; `created_at`. Permission catalog, maintained by controlled releases. |
| `user_roles` (T) | `id`; `tenant_id`; `user_id NOT NULL`; `role_id NOT NULL`; common audit fields. Unique `(tenant_id,user_id,role_id)`; tenant/user references an existing membership. |
| `role_permissions` (T RBAC link) | `id`; `tenant_id`; `role_id NOT NULL`; `permission_id NOT NULL`; common audit fields. Unique `(tenant_id,role_id,permission_id)`; permission grants are global definitions assigned to a tenant role. |
| `refresh_tokens` (global security) | `id`; `user_id NOT NULL`; `token_hash VARCHAR(64) NOT NULL UNIQUE` (SHA-256 hex); `family_id UUID NOT NULL`; `current_tenant_id UUID NULL`; `issued_at TIMESTAMPTZ NOT NULL`; `expires_at TIMESTAMPTZ NOT NULL`; `revoked_at TIMESTAMPTZ NULL`; `replaced_by_token_id UUID NULL`; `created_at`. Persist only a cryptographic hash, never the bearer token. |
| `audit_logs` (T) | `id`; `tenant_id NOT NULL`; `actor_user_id UUID NULL`; `action VARCHAR(100) NOT NULL`; `entity_type VARCHAR(100) NOT NULL`; `entity_id UUID NULL`; `occurred_at TIMESTAMPTZ NOT NULL`; `request_id VARCHAR(128) NULL`; `reason TEXT NULL`; `details JSONB NOT NULL DEFAULT '{}'`; common audit fields. Append-only tenant events. |
| `security_audit_logs` (global security) | `id`; `user_id UUID NULL`; `action VARCHAR(100) NOT NULL`; `request_id VARCHAR(128) NULL`; `details JSONB NOT NULL DEFAULT '{}'`; `occurred_at TIMESTAMPTZ NOT NULL`. Authentication/security events; do not store credentials or reset tokens. |
| `subscription_plans` (global) | `id`; `code TEXT NOT NULL`; `version INTEGER NOT NULL`; `name TEXT NOT NULL`; `currency CHAR(3) NOT NULL`; `price NUMERIC(12,2) NOT NULL`; `billing_interval TEXT NOT NULL`; `feature_limits JSONB NOT NULL`; `is_active BOOLEAN NOT NULL`; `created_at`. Unique `(code,version)`; changes to pricing create a new version. |
| `subscriptions` (T) | `id`; `tenant_id`; `plan_id NOT NULL`; `status TEXT NOT NULL`; `started_at TIMESTAMPTZ NOT NULL`; `current_period_start TIMESTAMPTZ NOT NULL`; `current_period_end TIMESTAMPTZ NOT NULL`; `cancel_at_period_end BOOLEAN NOT NULL`; `external_subscription_id TEXT NULL`; common audit fields. Partial unique tenant index for current/billable statuses; provider IDs must be unique within provider/account scope if used. |

### Hotel, inventory, and rates

| Table | Columns and meaning |
|---|---|
| `properties` (T) | `id`; `tenant_id`; `company_id NOT NULL`; `slug TEXT NOT NULL`; `name TEXT NOT NULL`; `timezone TEXT NOT NULL` (IANA); `currency CHAR(3) NOT NULL`; address fields; `status TEXT NOT NULL`; common audit fields. Tenant-local slug unique. |
| `room_types` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `code TEXT NOT NULL`; `name TEXT NOT NULL`; `description TEXT NULL`; `max_occupancy SMALLINT NOT NULL`; `base_occupancy SMALLINT NOT NULL`; `status TEXT NOT NULL`; common audit fields. `base_occupancy > 0`, `max_occupancy >= base_occupancy`. |
| `rooms` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `room_type_id NOT NULL`; `room_number TEXT NOT NULL`; `floor_label TEXT NULL`; `operational_status TEXT NOT NULL` (e.g. active/out_of_service); `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Operational status is separate from booking occupancy. |
| `facilities` (T) | `id`; `tenant_id`; `code TEXT NOT NULL`; `name TEXT NOT NULL`; `description TEXT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Tenant facility catalog. |
| `property_facilities` (T link) | `tenant_id`; `property_id NOT NULL`; `facility_id NOT NULL`; `details JSONB NOT NULL DEFAULT '{}'`; `created_at`, `created_by_user_id`; composite PK `(tenant_id,property_id,facility_id)`. |
| `room_rate_plans` (T) | `id`; `tenant_id`; `room_type_id NOT NULL`; `code TEXT NOT NULL`; `name TEXT NOT NULL`; `currency CHAR(3) NOT NULL`; `refundable BOOLEAN NOT NULL`; `status TEXT NOT NULL`; common audit fields. |
| `room_rate_calendar` (T) | `id`; `tenant_id`; `room_rate_plan_id NOT NULL`; `stay_date DATE NOT NULL`; `amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `minimum_stay SMALLINT NULL`; `is_closed BOOLEAN NOT NULL DEFAULT false`; common audit fields. Unique per plan/date; amount non-negative. |

### Guests, bookings, and stay operations

| Table | Columns and meaning |
|---|---|
| `guests` (T) | `id`; `tenant_id`; `first_name TEXT NOT NULL`; `last_name TEXT NOT NULL`; `normalized_email CITEXT NULL`; `phone TEXT NULL`; `preferred_locale TEXT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Store only necessary personal data; tenant-local email uniqueness is optional. |
| `bookings` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `guest_id NOT NULL`; `booking_code VARCHAR(40) NOT NULL`; `status VARCHAR(20) NOT NULL`; `check_in DATE NOT NULL`; `check_out DATE NOT NULL`; `adult_count SMALLINT NOT NULL`; `child_count SMALLINT NOT NULL`; `currency CHAR(3) NOT NULL`; `total_amount NUMERIC(12,2) NOT NULL`; `source TEXT NOT NULL`; `special_requests TEXT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Check checkout after check-in and nonnegative guest counts. Totals are server-calculated. |
| `booking_rooms` (T) | `id`; `tenant_id`; `booking_id NOT NULL`; `property_id NOT NULL`; `room_type_id NOT NULL`; `line_number SMALLINT NOT NULL`; `adults SMALLINT NOT NULL`; `children SMALLINT NOT NULL`; `currency CHAR(3) NOT NULL`; `room_amount NUMERIC(12,2) NOT NULL`; `tax_amount NUMERIC(12,2) NOT NULL`; `discount_amount NUMERIC(12,2) NOT NULL`; `rate_snapshot JSONB NOT NULL`; common audit fields. One requested physical room per line; retain server-calculated price/tax snapshots. |
| `room_allocations` (T) | `id`; `tenant_id`; `booking_room_id NOT NULL`; `property_id NOT NULL`; `room_id NOT NULL`; `room_type_id NOT NULL`; `check_in DATE NOT NULL`; `check_out DATE NOT NULL`; generated `stay DATERANGE`; `status TEXT NOT NULL` (`held`, `confirmed`, `checked_in`, `released`, `expired`); `hold_expires_at TIMESTAMPTZ NULL`; `released_at TIMESTAMPTZ NULL`; `created_at`, `created_by_user_id`. Composite FKs require the room and booking line to match tenant, property, and room type; active-range exclusion constraint applies. |
| `booking_status_history` (T, append-only) | `id`; `tenant_id`; `booking_id NOT NULL`; `sequence_no INTEGER NOT NULL`; `from_status TEXT NULL`; `to_status TEXT NOT NULL`; `changed_at TIMESTAMPTZ NOT NULL`; `actor_user_id UUID NULL`; `reason TEXT NULL`; `metadata JSONB NOT NULL DEFAULT '{}'`. Unique booking sequence; validate transitions in service. |
| `checkin_records` (T, append-only) | `id`; `tenant_id`; `booking_room_id NOT NULL`; `checked_in_at TIMESTAMPTZ NOT NULL`; `guest_id UUID NULL`; `actor_user_id UUID NULL`; `notes TEXT NULL`; `created_at`. Record arrival per room line; guest, when set, must belong to the same tenant. |
| `checkout_records` (T, append-only) | `id`; `tenant_id`; `booking_room_id NOT NULL`; `checked_out_at TIMESTAMPTZ NOT NULL`; `actor_user_id UUID NULL`; `notes TEXT NULL`; `created_at`. Checkout is an event; housekeeping/operational room state remains separate. |

### Finance

| Table | Columns and meaning |
|---|---|
| `guest_charges` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `guest_id NOT NULL`; `booking_id UUID NULL`; `charge_code TEXT NOT NULL`; `description TEXT NOT NULL`; `quantity NUMERIC(10,3) NOT NULL`; `unit_amount NUMERIC(12,2) NOT NULL`; `tax_amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `occurred_at TIMESTAMPTZ NOT NULL`; `status TEXT NOT NULL`; `created_at`, `created_by_user_id`. Posted charges are not deleted; adjustments/reversals are separate entries. |
| `payments` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `guest_id NOT NULL`; `booking_id UUID NULL`; `invoice_id UUID NULL`; `provider TEXT NOT NULL`; `provider_reference TEXT NULL`; `idempotency_key TEXT NULL`; `amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `status TEXT NOT NULL`; `paid_at TIMESTAMPTZ NULL`; `created_at`, `created_by_user_id`. Never store card number/CVV. Verify and idempotently process provider webhooks. |
| `refunds` (T) | `id`; `tenant_id`; `payment_id NOT NULL`; `provider TEXT NOT NULL`; `provider_reference TEXT NULL`; `amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `status TEXT NOT NULL`; `reason TEXT NULL`; `refunded_at TIMESTAMPTZ NULL`; `created_at`, `created_by_user_id`. Refund currency must match payment; cumulative refund cannot exceed captured payment (transactional service invariant). |
| `invoices` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `guest_id NOT NULL`; `booking_id UUID NULL`; `invoice_number TEXT NOT NULL`; `status TEXT NOT NULL`; `issued_at TIMESTAMPTZ NULL`; `due_at TIMESTAMPTZ NULL`; `currency CHAR(3) NOT NULL`; `subtotal NUMERIC(12,2) NOT NULL`; `tax_total NUMERIC(12,2) NOT NULL`; `total NUMERIC(12,2) NOT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Issued invoice is immutable; corrections use credit/reversal documents. |
| `invoice_items` (T) | `id`; `tenant_id`; `invoice_id NOT NULL`; `guest_charge_id UUID NULL`; `line_number SMALLINT NOT NULL`; `description TEXT NOT NULL`; `quantity NUMERIC(10,3) NOT NULL`; `unit_amount NUMERIC(12,2) NOT NULL`; `tax_amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `created_at`, `created_by_user_id`. Snapshot line detail and optional charge traceability. |
| `expense_categories` (T) | `id`; `tenant_id`; `code TEXT NOT NULL`; `name TEXT NOT NULL`; `is_active BOOLEAN NOT NULL`; common audit fields. Tenant-local category catalog. |
| `expenses` (T) | `id`; `tenant_id`; `property_id NOT NULL`; `category_id NOT NULL`; `description TEXT NOT NULL`; `amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; `expense_date DATE NOT NULL`; `vendor_name TEXT NULL`; `reference TEXT NULL`; `status TEXT NOT NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Posted expenses should be corrected by adjustment, not deletion. |
| `guest_ledger_entries` (T, append-only) | `id`; `tenant_id`; `property_id NOT NULL`; `guest_id NOT NULL`; optional booking/booking-room/charge/payment/refund references; `entry_type`; `side`; `amount NUMERIC(12,2) NOT NULL`; `currency CHAR(3) NOT NULL`; optional tax-rate snapshot, reason, idempotency key/fingerprint, reversal reference; `occurred_at`, `posted_at`, `created_by_user_id`. Runtime can select/insert only; corrections append opposite-side reversal or adjustment entries. |
| `payment_webhook_events` (T, append-only) | `id`; `tenant_id`; `payment_id NOT NULL`; `provider`; `provider_event_id`; `event_type`; `payload_sha256`; `received_at`. Unique provider event IDs and payload hashes prevent duplicate processing and detect event-ID content conflicts; raw card data and webhook payloads are not stored. |

#### Guest-ledger reconciliation

The ledger is the canonical guest receivable history; all amounts are positive
`NUMERIC(12,2)` values with an explicit ISO currency and a debit/credit side.
Per tenant, guest, property/booking filter, and currency, the outstanding
receivable is `SUM(debit) - SUM(credit)`. Room/service charges, taxes, refunds,
and debit adjustments are debits. Discounts, tax credits, captured payments,
and credit adjustments are credits. Thus a refund reverses some or all of a
payment's credit and increases the amount due; it does not erase the payment.
Only same-currency entries are reconciled together.

Front-desk checkout uses the booking's ledger receivable and is blocked while
the balance is positive. This includes posted service charges, payments,
refunds, and adjustments rather than only the original booking total.

Booking confirmations, guest charges, offline payments, refunds, and ledger
postings are persisted in the same transaction. Idempotency keys are scoped to
the tenant and operation and are fingerprinted to reject reuse with different
financial data. Discounts cannot exceed the remaining charge subtotal, and
associated tax credits cannot exceed posted tax. Refunds cannot cumulatively
exceed a captured payment. Invoice items snapshot eligible uninvoiced ledger
entries; expense reversals are new negative-reporting records, never edits or
deletions of posted records. Reports use property-local date boundaries and
return separate rows per currency.

### Tenant websites

| Table | Columns and meaning |
|---|---|
| `website_templates` (global) | `id`; `code TEXT NOT NULL`; `version INTEGER NOT NULL`; `name TEXT NOT NULL`; `schema JSONB NOT NULL`; `is_active BOOLEAN NOT NULL`; `created_at`. Versioned, platform-maintained template schema; tenant input is data only. |
| `tenant_websites` (T) | `id`; `tenant_id`; `template_id NOT NULL`; `domain TEXT NULL`; `status TEXT NOT NULL`; `draft_version_id UUID NULL`; `published_version_id UUID NULL`; `created_at`, `updated_at`, `created_by_user_id`, `updated_by_user_id`. Domain is verified/unique when assigned; published pointer must point to a version of this website. |
| `website_versions` (T, immutable after publish) | `id`; `tenant_id`; `website_id NOT NULL`; `version_number INTEGER NOT NULL`; `status TEXT NOT NULL`; `content JSONB NOT NULL`; `published_at TIMESTAMPTZ NULL`; `created_at`; `created_by_user_id`. Validate content against selected backend template schema; sanitize rich text; never execute tenant JavaScript or arbitrary HTML. |
| `website_media` (T) | `id`; `tenant_id`; `website_version_id NOT NULL`; `blob_key TEXT NOT NULL`; `media_type TEXT NOT NULL`; `alt_text TEXT NULL`; `byte_length BIGINT NOT NULL`; `created_at`; `created_by_user_id`. Store private Blob object identifiers/metadata, not secrets or unrestricted URLs. |

## 9. Implementation status

The design was approved. Alembic revision `0003_domain_schema` implements the
initial hotel, booking, finance, subscription, and website tables on top of the
tenant-isolation and authentication revisions. Revision `0004_tenant_onboarding`
adds the permission catalog and audited tenant provisioning/membership policies.
Revision `0005_platform_dashboard_read` adds read-only RLS access for verified
platform administrators, tied to a committed platform audit event.
Revision `0006_platform_company_management` adds audited platform status updates
with restricted runtime column grants.
The revisions enforce tenant RLS, composite tenant-aware references, and active
room-allocation overlap constraints. Offline SQL generation and ORM import have
passed, but the revisions have not been applied to production. Real-PostgreSQL
integration tests must run against a migrated PostgreSQL instance before
deployment.

Revision `0013_financial_ledger` adds append-only guest-ledger postings,
webhook-event idempotency, ledger-backed invoice items, refund/expense
idempotency and reversal support, finance permissions, and a backfill from
existing posted bookings, guest charges, payments, and refunds. The finance API
supports ledgers, charges, discounts/tax credits, adjustments/reversals,
payments/refunds, invoices, property expenses, and reports. Provider-specific
payment-intent creation/capture remains the responsibility of a future gateway
adapter; the current payment endpoint records offline payments, while webhook
processing verifies signed events for matching pending provider payments.

Platform roles are intentionally not stored in tenant `roles`: platform access
uses the explicit audited `platform_admin_grants` path. Room allocations include
`room_type_id` as a constraint column so PostgreSQL can enforce that the allocated
physical room matches the room type requested by the booking line.
