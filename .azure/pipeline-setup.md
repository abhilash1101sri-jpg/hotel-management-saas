# Azure deployment preparation

This repository deploys native Linux App Service applications. It does not create
Azure resources. Create and configure the resources below before enabling the
release pipelines.

## Resource checklist

Create one isolated deployment target for each environment: Dev, QA, UAT, Preprod,
and Production. Use the specified Dev names and the same environment suffix pattern
for the remaining stages.

- Resource group and Linux App Service plan in the selected region. Separate the
  production plan or otherwise provide production capacity and isolation.
- Linux App Service for FastAPI on Python 3.12, named
  `hotel-saas-api-<environment>`.
- Linux App Service for Angular on Node.js 22 LTS, named
  `hotel-saas-frontend-<environment>`.
- Azure Database for PostgreSQL Flexible Server and database. Prefer private
  networking, dedicated delegated subnets, and private DNS; keep production data
  separate from non-production. Provision separate `hotel_runtime` and
  `hotel_migrator` roles using
  [the role bootstrap script](../backend/scripts/bootstrap_database_roles.sql).
- Azure Blob Storage account and private container(s).
- Azure Key Vault using RBAC authorization, soft delete, and purge protection.
- Application Insights resource and connection string.
- Azure DevOps service connection using workload identity federation, scoped to the
  deployment targets, and Azure Pipelines Environments named `Dev`, `QA`, `UAT`,
  `Preprod`, and `Production`.

The current application has no Blob Storage operations or database schema. The API
does not run migrations at startup. Configure PostgreSQL connectivity and Blob
Storage access for the platform now; business code that uses Blob Storage and
migrations must be added as those features are implemented.

## Azure portal setup

Repeat the environment-specific steps for each stage.

1. **Resource group and plan** — In the Azure portal, open **Resource groups →
   Create** and choose the subscription, region, and environment boundary. Select
   **Create a resource → Web App** and create a Linux App Service plan with an
   approved SKU (Basic or higher for App Service Health check support). A plan can
   host both apps in one environment if their scaling and isolation requirements
   permit it.
2. **API Web App** — Create another **Web App**, choose **Code**, **Linux**, Python
   **3.12**, the environment resource group and plan, and name it
   `hotel-saas-api-<environment>`. The Dev name is `hotel-saas-api-dev`.
3. **Frontend Web App** — Create a **Web App** with **Code**, **Linux**, Node.js
   **22 LTS**, the environment resource group and plan, and name it
   `hotel-saas-frontend-<environment>`. The Dev name is
   `hotel-saas-frontend-dev`.
4. **API app settings and startup** — On the API Web App open **Settings →
   Environment variables** (older portal blades show **Configuration**). Add:
   - `ENVIRONMENT` = the environment name.
   - `CORS_ORIGINS` = a JSON array containing only the exact HTTPS frontend origin,
     for example `["https://hotel-saas-frontend-dev.azurewebsites.net"]`.
   - `PYTHONPATH` = `/home/site/wwwroot/.python_packages/lib/site-packages`.
   - `SCM_DO_BUILD_DURING_DEPLOYMENT` = `false` (runtime dependencies are packaged
     by CI, not rebuilt during each promotion).
   - `DATABASE_URL` = a Key Vault reference for the `hotel_runtime` role, not a
     plaintext value. This role must not own application tables or have
     `BYPASSRLS`.
   - `APPLICATIONINSIGHTS_CONNECTION_STRING` = the environment's connection string.

   Under **Configuration → General settings**, set the startup command to
   `python -m uvicorn hotel_management.main:app --app-dir src --host 0.0.0.0 --port 8000`.
   The release task also applies this command at deployment.
5. **Frontend app settings and startup** — On the frontend Web App add
   `API_BASE_URL` = the environment's API HTTPS URL under **Settings → Environment
   variables**. Set **Configuration → General settings → Startup Command** to
   `node server.mjs`. The packaged Node host serves the Angular build and returns
   `index.html` for SPA routes; it serves runtime API configuration from the app
   setting, so the static artifact is unchanged across environments. Under
   **Monitoring → Health check**, set the frontend path to `/`.
6. **Managed identity and Key Vault** — On each API Web App open **Identity →
   System assigned → On → Save**. Create a Key Vault secret such as `DATABASE-URL`
   containing the PostgreSQL SQLAlchemy async URL. In the vault, open **Access
   control (IAM) → Add role assignment**, select **Key Vault Secrets User**, and
   assign it to the API app's managed identity. Set `DATABASE_URL` to
   `@Microsoft.KeyVault(SecretUri=https://<vault-name>.vault.azure.net/secrets/DATABASE-URL/)`.
   Verify the reference status after saving. Ensure vault networking permits the
   app's VNet path. Never configure `MIGRATION_DATABASE_URL` on the API Web App.
   Store the `hotel_migrator` connection separately for a controlled release
   operator or migration agent that can reach the private database.
7. **PostgreSQL networking** — Create an Azure Database for PostgreSQL Flexible
   Server and database. Under **Networking**, select private access/VNet
   integration, choose a PostgreSQL-delegated subnet and private DNS zone, and do
   not enable unrestricted public access. On each API app, use **Networking → VNet
   integration** to attach the VNet through a separate subnet delegated to
   `Microsoft.Web/serverFarms`. Link the private DNS zone to the VNet. Confirm the
   app can resolve and connect to the server using TLS before testing `/ready`.
8. **Blob Storage** — Create the storage account and private container(s). On the
   storage account open **Access control (IAM) → Add role assignment**, choose
   **Storage Blob Data Contributor**, and assign it to the API managed identity at
   the narrowest suitable scope. If using private endpoints, configure VNet
   integration and private DNS. No storage key belongs in application settings.
9. **Application Insights** — Create an Application Insights resource for each
   environment. Copy its connection string into
   `APPLICATIONINSIGHTS_CONNECTION_STRING` on the API Web App. The backend's Azure
   Monitor OpenTelemetry SDK initializes when this setting is present.
10. **Health check and CORS** — On the API Web App open **Monitoring → Health check**
    and set the path to `/ready`; this endpoint runs `SELECT 1` and returns
    unavailable if the database is not reachable. `/health` is process-only. Keep
    `CORS_ORIGINS` restricted to that environment's exact frontend HTTPS origin;
    the API applies CORS middleware and credentials are disabled.
11. **Azure DevOps service connection** — In Azure DevOps open **Project settings →
    Service connections → New service connection → Azure Resource Manager**. Use
    **Workload identity federation**, name the connection
    `hotel-saas-azure-wif`, and authorize the two release pipelines. Grant its
    identity **Website Contributor** scoped to the target Web Apps (or an
    equivalent least-privilege custom role); do not grant subscription-wide
    Contributor. If your organization's portal
    offers automatic federation setup, complete the generated Entra registration
    and federated credential flow.
12. **Azure Pipelines environments and approvals** — Open **Pipelines → Environments**
    and create `Dev`, `QA`, `UAT`, `Preprod`, and `Production`. For each environment
    use **Approvals and checks** to configure authorized approvers and any required
    branch-control or business checks. Protect Production with explicit approval
    and prevent self-approval where supported. The YAML deploys main-branch artifacts
    to Dev only; a release- or hotfix-branch artifact advances through Dev, QA, UAT,
    Preprod, and Production. Stages consume the same pipeline artifact and do not
    rebuild it.
13. **Create the Azure DevOps pipelines** — In **Pipelines → New pipeline**, select
    the repository and **Existing Azure Pipelines YAML file**. Create one pipeline
    for `/azure-pipelines/backend-release.yml` and one for
    `/azure-pipelines/frontend-release.yml`. Create the existing CI pipelines as
    well for PR validation; keep deployment service connections unavailable to PR
    validation. Replace the sample default-host URLs in the release YAML with
    approved custom-domain URLs if using custom domains.

## Deployment and smoke checks

The API deployment smoke test checks `/health`, database-backed `/ready`, and a CORS
preflight from that environment's frontend origin. The frontend deployment smoke
test checks `/`, the `/login` deep link, and `/runtime-config.js` for the expected
API URL. A release stage fails if any check fails.

The API readiness probe verifies connectivity only. Apply Alembic revisions as a
separate controlled release step from a network-connected migration agent/operator,
using `MIGRATION_DATABASE_URL`; do not run schema migrations at application startup.
Backend CI provisions a disposable local PostgreSQL instance and exercises RLS using
separate admin and runtime roles.
