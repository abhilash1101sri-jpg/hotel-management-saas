
# GitHub Copilot Instructions
# Hotel Management SaaS Platform

## 1. Project Overview

We are building a production-oriented, multi-tenant Hotel Management SaaS application.

Technology stack:
- Frontend: Angular 21
- Backend: Python FastAPI
- Database: PostgreSQL
- ORM: SQLAlchemy 2.x
- Migrations: Alembic
- Hosting: Azure App Service
- CI/CD: Azure DevOps Pipelines
- Repository: Azure DevOps Git
- Storage: Azure Blob Storage
- Secrets: Azure Key Vault
- Monitoring: Azure Application Insights

IMPORTANT:
- Do not use Docker.
- Do not create Dockerfiles.
- Do not create docker-compose files.
- Do not introduce Kubernetes.
- Use native Azure App Service deployment.
- Use Pull Requests for code integration.
- Start with a modular monolith architecture.
- Do not introduce microservices without approval.

## 2. SaaS Business Architecture

The application supports multiple companies (tenants).

Each company can manage multiple hotel properties.

Platform hierarchy:

Super Admin
  ├── Company A
  │    ├── Hotel Property 1
  │    ├── Hotel Property 2
  │    └── Hotel Property 3
  │
  ├── Company B
  │    ├── Hotel Property 1
  │    └── Hotel Property 2
  │
  └── Company C

A user may belong to multiple companies through user memberships.

Each company has its own administration workspace.

The platform owner has a separate Super Admin workspace.

## 3. Architecture Principles

Follow these principles:

- Keep business modules independent.
- Follow separation of concerns.
- Use clean and maintainable code.
- Avoid duplicate business logic.
- Use dependency injection.
- Keep controllers/routers thin.
- Put business rules inside service classes.
- Keep database queries inside repositories.
- Use typed request and response models.
- Follow SOLID principles where appropriate.
- Do not overengineer simple features.
- Prefer reusable components and services.
- Preserve existing project conventions.

## 4. Multi-Tenant Security Rules

Tenant isolation is a mandatory security boundary.

- Every tenant-owned table must contain tenant_id.
- Never trust tenant_id received from the browser without validating membership.
- Resolve authenticated tenant context from verified user membership.
- Apply tenant filtering in every repository query.
- Use PostgreSQL Row-Level Security (RLS).
- Use tenant-aware foreign keys and unique constraints.
- Runtime database role must not own protected tables or have BYPASSRLS.
- Use transaction-local tenant context.
- Test pooled database connections for tenant-context leakage.
- Prevent users from accessing another company's records.
- Add negative cross-tenant security tests.
- Super Admin access must be explicit and audited.

Never bypass tenant isolation to make a feature work.

## 5. Backend Coding Standards

Use:
- Python type hints.
- FastAPI dependency injection.
- Pydantic schemas.
- SQLAlchemy 2.x async.
- asyncpg.
- Alembic migrations.
- pytest.

Rules:
- Use Decimal for financial calculations.
- Never use float for money.
- Use PostgreSQL NUMERIC for monetary columns.
- Use DATE for hotel stay dates.
- Use TIMESTAMPTZ for event timestamps.
- Store an IANA timezone per property.
- Do not use create_all() in production.
- Never expose ORM objects directly as API contracts.
- Validate business rules in services.
- Use explicit transaction boundaries.
- Use structured logging and centralized error handling.

Backend layering:

Router → Schema → Service → Repository → Model

## 6. Angular Coding Standards

Use:
- Angular 21.
- Standalone components.
- Strict TypeScript.
- Lazy-loaded routes.
- Signals for suitable UI state.
- RxJS for asynchronous streams.
- Reactive Forms for complex forms.
- Functional guards and interceptors.

Application areas:
- Core
- Shared
- Super Admin
- Company Admin
- Public Website

Rules:
- Keep public website and admin layouts separate.
- Always put Angular component markup in a separate external `.html` file and reference it with `templateUrl`; do not use the inline `template` property.
- Always put component styles in a separate `.scss` file and reference it with `styleUrl` or `styleUrls`; do not use the inline `styles` property.
- Use Bootstrap 5 grid, spacing, and responsive utility classes for page layouts. Load Bootstrap through the frontend package and Angular build configuration; use component SCSS for product-specific visual styling and accessibility states.
- Use typed API services.
- Avoid any wherever possible.
- Implement loading, error, empty and success states.
- Use reusable components.
- Follow responsive design.
- Consider accessibility and keyboard navigation.
- Use permission-based menus for UX.
- Never rely on Angular guards for backend security.
- Never put secrets in frontend environment files.

## 7. Hotel Business Rules

- A company can own multiple properties.
- A property can have multiple room types.
- A room belongs to a property and room type.
- Room operational status is separate from booking status.
- A checked-out room may require housekeeping before it becomes available.
- Booking intervals use [check_in, check_out).
- Prevent overlapping active room allocations at database level.
- Temporary booking holds must expire.
- Server calculates room rates, taxes, discounts and fees.
- Never trust totals submitted by the frontend.
- Validate booking status transitions.
- Record booking status history.

## 8. Financial Rules

- Use Decimal and NUMERIC.
- Every monetary record must have a currency.
- Do not delete posted financial transactions.
- Use reversal or adjustment entries.
- Maintain traceable guest ledger entries.
- Support room charges, additional services, taxes, discounts, payments and refunds.
- Never store raw payment card numbers or CVV.
- Verify payment webhooks and process them idempotently.

## 9. Website Builder Rules

- Use predefined, versioned website templates.
- Allow tenants to customize supported content and images.
- Validate website configuration on the backend.
- Sanitize rich text.
- Never execute tenant-provided JavaScript or arbitrary HTML.
- Store media in Azure Blob Storage.
- Maintain draft and published website versions.
- Publishing must be atomic.
- Keep version history and rollback support.

## 10. Azure Deployment Rules

- Use Azure App Service native runtime deployment.
- Do not introduce Docker or container-based deployment.
- Use Azure DevOps pipelines.
- Use PR validation for builds and tests.
- Protect main, release, preprod and prod branches.
- Build once and promote the same artifact across environments.
- Keep environment configuration outside build artifacts.
- Use Key Vault and Managed Identity where supported.
- Run migrations as controlled release steps.
- Add health checks and post-deployment smoke tests.

## 11. Testing Principles

Every feature should include appropriate tests.

Backend:
- Unit tests.
- API integration tests.
- Database tests.
- Authorization tests.
- Tenant isolation tests.

Frontend:
- Component tests.
- Service tests.
- Form validation tests.
- Permission behavior tests.

Critical workflows:
- Booking concurrency.
- Inventory allocation.
- Payment idempotency.
- Financial calculations.
- Tenant isolation.
- Database migration upgrades.

Use PostgreSQL integration tests for RLS. SQLite is not an acceptable substitute for RLS testing.

## 12. Mandatory Development Workflow

Before implementing any feature:

1. Inspect existing project structure.
2. Understand existing coding conventions.
3. Explain the proposed implementation.
4. List files to create or modify.
5. Explain database changes.
6. Explain API changes.
7. Explain security considerations.
8. Define test cases.
9. Wait for approval before major changes.

After implementation:

1. Summarize changes.
2. List modified files.
3. Explain important technical decisions.
4. Run relevant tests.
5. Run lint and build.
6. Report exact test results.
7. Identify remaining limitations.
8. Suggest a commit message.

Never claim tests passed unless they were actually executed.

## 13. AI Development Principles

- Never modify unrelated files.
- Never delete existing functionality without approval.
- Never introduce unnecessary dependencies.
- Never hardcode credentials.
- Never create fake API responses for completed features.
- Never leave incomplete buttons or placeholder implementations.
- Never weaken security checks to pass tests.
- Ask questions when requirements are unclear.
- Implement features in small, reviewable increments.
- Explain assumptions before making architectural decisions.

The developer is the final decision-maker.
