# Azure Pipelines

This directory contains CI validation pipelines and native App Service release
pipelines for the Angular frontend and FastAPI backend.

## Azure DevOps setup

1. In **Pipelines → New pipeline**, select the Azure Repos Git repository and choose **Existing Azure Pipelines YAML file**. Create one pipeline for `/azure-pipelines/angular-ci.yml` and another for `/azure-pipelines/backend-ci.yml`.
2. Grant each pipeline access to the repository. No service connection, secret, or deployment permission is required for these CI pipelines.
3. Configure **Repos → Branches → Branch policies → Build validation** for `main`, `preprod`, `prod`, and each protected `release/*` branch. Add both pipelines as required validation builds. Set the path filters to `/frontend/*` (plus `/azure-pipelines/angular-ci.yml`) for Angular and `/backend/*` (plus `/azure-pipelines/backend-ci.yml`) for FastAPI, so unrelated changes do not queue both builds. Apply the release-branch policies when each release branch is created.
4. Azure Repos Git PR validation is triggered by these branch build-validation policies. The YAML `trigger` path filters control CI runs on branch updates; they are not a substitute for PR policies. The pipelines intentionally contain no deployment stage or PR deployment trigger.
5. Create the separate release pipelines from `backend-release.yml` and
   `frontend-release.yml`. They build and test once, publish one immutable artifact,
   deploy it to Dev, and promote that same artifact through QA, UAT, Preprod, and
   Production for release-branch runs. Main-branch runs deploy to Dev only. Configure
   environment approvals in Azure DevOps; do not grant deployment permissions to PR
   validation.

The Angular pipelines use Node.js 22.12.0, npm 11.21.3, and
`frontend/package-lock.json`; release packaging includes the production build and
native Node SPA host. The backend pipelines use Python 3.12 and `backend/uv.lock`;
release packaging includes the locked runtime dependencies. CI checks include
Ruff, pytest, pip-audit, Angular tests, and Node static-host tests. No Python type
checker is configured.

Complete the manual resource and portal setup in
[pipeline-setup.md](../.azure/pipeline-setup.md). Follow [the Azure DevOps branching
and PR strategy](../docs/branching-and-pr-strategy.md). Do not deploy from feature
branches or PR validation. Deploy with native Azure App Service runtimes; do not use
Docker or container-based deployment.
