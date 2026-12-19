# Authentication implementation

## Endpoints

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/change-password`
- `POST /api/v1/auth/select-tenant`
- `POST /api/v1/auth/forgot-password`
- `POST /api/v1/auth/reset-password`
- `GET /api/v1/super-admin/companies`
- `GET /api/v1/super-admin/companies/{tenant_id}`
- `PATCH /api/v1/super-admin/companies/{tenant_id}/status`
- `GET /api/v1/super-admin/dashboard`
- `POST /api/v1/super-admin/tenants`
- `GET /api/v1/tenants/members`
- `POST /api/v1/tenants/members`

Login returns the user and active memberships, not bearer tokens in JSON. The
frontend selects one membership and posts its tenant ID; the server verifies
the active membership, company, and tenant before issuing a tenant-scoped access
cookie. Every ordinary tenant request takes the tenant from the signed access
token and revalidates the membership inside the database transaction.

## Credential and cookie controls

- Passwords use Argon2id (`argon2-cffi`); raw passwords are never persisted.
- Access JWTs use HS256 with an environment-supplied secret of at least 32
  characters, issuer/audience checks, a unique token ID, and a configurable
  60–900 second lifetime (300 seconds by default).
- Refresh credentials are high-entropy opaque values. Only their SHA-256 hashes
  are stored. Each refresh revokes the old token and inserts a replacement in
  the same family. Reuse of a revoked token revokes the family.
- Access and refresh cookies are HttpOnly, SameSite=Lax, and Secure outside
  development/test. The CSRF cookie is not HttpOnly and is validated against
  the `X-CSRF-Token` header with constant-time comparison. Its nonce is
  HMAC-signed with the access-token secret to prevent cookie-injection bypasses.
- Login, forgot-password, and reset-password enforce the configured explicit
  CORS origin list when an Origin header is present. Cookie-authenticated
  mutations also require the CSRF token.
- Logout revokes the refresh token. A previously issued access JWT may remain
  valid for at most its short remaining lifetime.

Use Key Vault for `ACCESS_TOKEN_SECRET`, SMTP credentials, and database
credentials. Set a shared `COOKIE_DOMAIN` only when the UI and API are deployed
on separate subdomains of the same site. Never use wildcard CORS origins with
credentials.

## Password reset delivery

Reset requests are deliberately generic for unknown accounts. Delivery is
configured through SMTP (`SMTP_HOST`, `SMTP_PORT`, optional credentials,
`SMTP_FROM_EMAIL`) and `PASSWORD_RESET_URL`. The token is stored hashed, sent
only in the email URL, expires after 30 minutes, and is invalidated after use.
SMTP failure is logged and returns HTTP 503; the request is not reported as
accepted when delivery failed.

## Tenant onboarding and membership management

`GET /api/v1/super-admin/dashboard` is restricted to users with an active
`platform_admin_grants` entry. Each read is recorded in the global security
audit log before summary counts are queried. The read-only RLS policy requires
both the active grant and the committed audit event in the transaction-local
platform context. The API returns only aggregate tenant, company, property,
booking, and subscription counts and disables caching.

Company listing supports bounded pagination, tenant-status filtering, and
search by tenant slug or company name. Company details are read through the
same audited platform access path. Status changes require CSRF validation and
an `X-Admin-Access-Reason`; they update tenant and company status together,
write a global security audit event, and append a tenant audit event. Closed
tenants cannot be reactivated.

`POST /api/v1/super-admin/tenants` creates a tenant, its company profile, the
initial owner account and active membership, tenant-scoped owner/staff roles, and
the permission assignments. It requires an active `platform_admin_grants` record,
a valid CSRF token, and an `X-Admin-Access-Reason` header. A global security
audit event is committed before provisioning, and a tenant audit event is
written in the provisioning transaction. The Super Admin supplies the owner's
email, name, and temporary password; the password is hashed before persistence,
is never returned by the API, and is not included in audit details. No email
invitation is sent.

The owner's first login requires a password change. The login identity includes
`mustChangePassword`; authenticated API requests are blocked until the owner
changes the password with `POST /api/v1/auth/change-password`. The operation
requires the current password and CSRF validation, revokes existing refresh
sessions, clears the authentication cookies, and requires a fresh login. The
initial owner receives all tenant permissions. The built-in `tenant_staff` role
receives read-only property, inventory, and booking permissions.

`GET /api/v1/tenants/members` and `POST /api/v1/tenants/members` require the
`tenant.memberships.manage` permission and a verified tenant session. Adding a
member requires an existing active user with password credentials and assigns
the least-privileged `tenant_staff` role. Membership rows remain tenant-scoped
and RLS policies independently restrict writes to the tenant owner permission
or the explicitly audited platform-admin path.

## Provisioning limitations

Migration 0002 adds nullable `users.password_hash`, refresh/reset token storage,
security audit events, and tenant-scoped RBAC tables protected by forced RLS.
Migration 0015 adds the first-login password-change flag and grants the runtime
role only the user columns required for owner provisioning and password updates.
The nullable hash allows existing identity records to be upgraded; those users
cannot sign in until a trusted provisioning flow sets an Argon2id hash. Email
invitations, role editing, membership removal, and tenant self-service signup are
not exposed. PostgreSQL-backed onboarding and membership tests require the real
admin/runtime test database URLs.
