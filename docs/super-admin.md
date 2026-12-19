# Super Admin

The Super Admin workspace is available under `/super-admin`. The Angular route guard
checks the current identity for platform-admin status as a user-experience measure;
every protected API independently requires an active platform-admin grant.

Platform-wide reads use `audited_platform_access_transaction`: the access event is
committed before the read transaction starts, and the transaction-local audit identity
is used by the platform read policies. Sensitive changes require an
`X-Admin-Access-Reason` header and CSRF/origin validation. Responses containing
platform data are marked `Cache-Control: no-store`.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/super-admin/dashboard` | Platform summary cards |
| `GET /api/v1/super-admin/companies` | Filtered, paginated company list |
| `GET /api/v1/super-admin/companies/{tenant_id}` | Company details |
| `PATCH /api/v1/super-admin/companies/{tenant_id}/status` | Activate or suspend a company |
| `POST /api/v1/super-admin/tenants` | Create a tenant, company, and initial owner account |
| `GET /api/v1/super-admin/subscription-plans` | Paginated plan versions |
| `POST /api/v1/super-admin/subscription-plans` | Create an immutable plan version |
| `PATCH /api/v1/super-admin/subscription-plans/{plan_id}/status` | Activate or deactivate a plan version |
| `GET /api/v1/super-admin/website-templates` | Paginated template versions |
| `POST /api/v1/super-admin/website-templates` | Create an immutable website-template version |
| `PATCH /api/v1/super-admin/website-templates/{template_id}/status` | Activate or deactivate a template version |
| `GET /api/v1/super-admin/usage` | Paginated tenant usage; filter by status and slug |
| `GET /api/v1/super-admin/reports/overview` | Platform totals and status breakdowns |
| `GET /api/v1/super-admin/audit-logs` | Paginated, filterable security audit events |

Collection endpoints accept `limit` (maximum 100) and `offset`. Report `startDate` and
`endDate` filters apply inclusively to booking check-in dates. Tenant usage counts
current subscriptions in `trialing`, `active`, or `past_due` status.

Website templates accept only the supported `classic`, `modern`, or `boutique` layouts
and allowlisted sections. Tenant-provided HTML and JavaScript are not accepted.
Subscription plans and website templates retain prior versions; activation switches
the active version without deleting historical records.

Tenant onboarding creates the company owner using the email, display name, and
temporary password supplied by the Super Admin. The password is hashed before
storage and never returned or written to audit details. No invitation email is
sent; share the password through a secure channel. The owner must change it at
first sign-in before accessing protected API operations.

## Frontend

The responsive pages use standalone Angular components with external HTML templates,
SCSS, and Bootstrap layout utilities:

- `/super-admin/companies`
- `/super-admin/subscription-plans`
- `/super-admin/website-templates`
- `/super-admin/tenant-usage`
- `/super-admin/reports`
- `/super-admin/audit-logs`

The route guard does not replace backend authorization or database row-level security.
