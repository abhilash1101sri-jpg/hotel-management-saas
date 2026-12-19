# Azure DevOps Git branching and pull request strategy

This strategy defines how application changes are reviewed, validated, released, and
promoted across environments. It does not add or enable deployment automation.

## Branch model

| Branch | Purpose | Source / update rule |
| --- | --- | --- |
| `main` | Integration branch and source for Dev | Feature PRs only; release branches are cut from a reviewed `main` commit. |
| `feature/*` | A scoped feature or work item | Branch from `main`; merge to `main` by PR. |
| `release/*` | Stabilization for one semantic version | Cut from `main`; accept only release fixes by PR. |
| `preprod` | Audit/reference branch for the code approved for preproduction | Update by reviewed PR from the approved release or hotfix branch. |
| `prod` | Audit/reference branch for the code approved for production | Update by reviewed PR after production approval. |
| `hotfix/*` | An urgent production correction | Branch from the current `prod` commit or production tag; merge by PR and backport to `main` and any active release branch. |

Use lowercase kebab-case identifiers:

- `feature/1234-guest-search`
- `release/1.0.0`
- `hotfix/5678-payment-rounding`

Keep branches focused and short-lived. Do not commit directly to protected branches,
force-push them, or delete them outside the repository-maintenance process.

## Pull request workflow

1. Create a `feature/<work-item>-<slug>` branch from `main`.
2. Open a PR targeting `main`. PR build validation runs the relevant frontend and
   backend checks; it must not deploy the branch or its PR build.
3. After the PR passes policy and is completed, the `main` revision is eligible for
   a Dev deployment. A main-branch pipeline run builds once and deploys to Dev only.
4. When a release is authorized, cut `release/<major>.<minor>.<patch>` from a
   specific reviewed `main` commit. Release fixes go to that branch by PR and are
   also brought back to `main` by PR.
5. Build a versioned, immutable release artifact from the release branch. Deploy that
   artifact to Dev, then promote the exact same artifact through QA, UAT, Preprod, and
   Production. Hotfix branches use the same staged promotion. If a change is needed,
   make a reviewed branch change and produce a new artifact; do not silently replace
   or rebuild the artifact already under test.
6. Record the release commit and artifact version in the deployment/release record.
   Update `preprod` and `prod` by reviewed PRs to record the promoted source revision;
   those branch updates must not rebuild or substitute the promoted artifact.

Feature-branch and PR validation builds are for verification only. Never configure a
deployment trigger for an unreviewed feature branch or PR. Build validation should
not have deployment credentials or permission to deploy.

### Branching diagram

```mermaid
flowchart LR
    F["feature/1234-guest-search"] -->|"PR + required validation"| M["main"]
    M -->|"main build; Dev only"| D["Dev"]
    M -->|"cut release/1.0.0"| R["release/1.0.0"]
    R -->|"one immutable artifact"| RD["Dev (release candidate)"]
    RD --> QA["QA"]
    QA --> UAT["UAT"]
    UAT -->|"approval; promote same artifact"| PRE["Preprod"]
    PRE -->|"approval; promote same artifact"| PROD["Production"]
    PRE -. "reviewed source-ref PR" .-> PREB["preprod branch"]
    PROD -. "reviewed source-ref PR" .-> PRODB["prod branch"]
    PRODB -->|"urgent fix branch"| H["hotfix/5678-payment-rounding"]
    H -->|"PR and validation; backport"| M
    H -->|"build immutable patch artifact"| HA["Hotfix artifact"]
    HA --> HD["Dev"]
    HD --> HQA["QA"]
    HQA --> HUAT["UAT"]
    HUAT -->|"approval; promote same artifact"| PRE
```

The `preprod` and `prod` branches are source-revision references, not deployment
artifacts. Environment deployment approval and artifact identity are authoritative.

## PR approval and validation policies

Minimum reviewer requirements:

| Target branch | Minimum approvals | Additional requirement |
| --- | ---: | --- |
| `main` | 1 | Reviewer must not be the PR author; latest pusher cannot approve their own latest changes. |
| `release/*` | 2 | At least one reviewer must be familiar with the affected area or release ownership. |
| `preprod` | 2 | Release owner and an independent reviewer; approval does not itself deploy. |
| `prod` | 2 | Release owner and an independent production/change approver. |

Apply the following policies to every protected target branch:

- Require the minimum number of reviewers above. Do not count the author as a
  reviewer. Reset approvals when new changes are pushed and require approval of the
  most recent iteration.
- Require a successful build-validation pipeline. For `main`, validate the changes
  affected by the PR, including backend tests/lint and frontend tests/build as
  applicable. Release and environment-reference PRs must also pass the relevant
  release validation.
- Require all PR comments to be resolved before completion.
- Require linked work items for feature and hotfix PRs; link a release record for
  release and environment-promotion PRs.
- Use squash merge for feature/hotfix work to keep integration history readable.
  Preserve release and promotion traceability through PR links, release tags, and
  artifact metadata.
- Disable policy bypass for normal contributors. Any exceptional bypass must be
  limited to designated administrators, documented, and followed by retrospective
  review.

The pipeline configured as build validation must build and test only. Deployment
permissions, service connections, and secrets must not be exposed to PR validation
jobs.

## Commit messages

Use the Conventional Commits shape:

```text
<type>(<optional-scope>): <imperative summary>
```

Recommended types: `feat`, `fix`, `docs`, `test`, `refactor`, `build`, `ci`, and
`chore`. Keep the subject concise and imperative. Add a body when context is useful.
Use `!` and a `BREAKING CHANGE:` footer for incompatible changes.

Examples:

```text
feat(bookings): validate stay date ranges
fix(auth): reject expired refresh tokens
docs: describe production promotion approvals
feat(api)!: require a property timezone
```

Link the relevant Azure Boards work item from the PR. A commit message may include
the work item ID when the team enables and uses that convention.

## Release versioning and artifacts

Use Semantic Versioning (`MAJOR.MINOR.PATCH`) for production releases:

- Increment `MAJOR` for incompatible public API or operational changes.
- Increment `MINOR` for backward-compatible functionality.
- Increment `PATCH` for backward-compatible fixes.

Name release branches `release/<version>`, for example `release/1.0.0`. Identify
pre-release candidates as `v1.0.0-rc.1`, `v1.0.0-rc.2`, and so on. Tag the final
production source revision `v1.0.0`. Record the source commit SHA and immutable build
artifact identifier for every candidate and final release. A changed source commit
requires a new artifact; promotion between environments uses the same artifact
without rebuilding.

## Hotfix workflow

1. Branch `hotfix/<work-item>-<slug>` from the current `prod` revision or its
   production tag.
2. Make the smallest safe correction and open PRs with the required reviewers and
   build validation. Merge/backport the fix into `main` and any active release
   branch so it is not lost in future releases.
3. Build a uniquely versioned patch artifact from the reviewed hotfix revision.
   Validate it in QA/UAT as appropriate for incident severity and policy.
4. Promote that exact artifact through Preprod and Production using environment
   approvals. Update the `preprod` and `prod` reference branches by reviewed PRs and
   record the artifact and source commit in the incident/release record.

Do not edit `prod` directly or deploy an unreviewed hotfix branch. Emergency policy
exceptions require an authorized, documented break-glass approval and retrospective
review.

## Azure DevOps portal configuration

Configure these controls in Azure DevOps; this document does not configure the
organization or project:

1. **Repository permissions** — In **Project settings → Repositories → Security**,
   restrict `Contribute`, `Force push (rewrite history, delete branches)`, and
   `Bypass policies when completing pull requests` on `main`, `preprod`, and `prod`.
   Apply equivalent protections to each `release/*` branch when it is created.
   Grant branch updates through PR completion to the intended contributor groups.
   Restrict branch deletion and policy bypass to repository administrators. Review
   inherited permissions so a broad group does not regain a denied capability.
2. **Branch policies** — In **Repos → Branches → Branch policies**, configure the
   reviewer counts, self-approval/last-pusher restrictions, approval reset, build
   validation, and comment-resolution requirements for `main`, `preprod`, and
   `prod`. Configure the same policies for each `release/*` branch when it is
   created; verify the policies before accepting release PRs.
3. **Build validation** — Add the build pipeline as a required build-validation
   policy on each protected branch. Set a suitable expiration so a changed target or
   stale validation requires a new run. Ensure the validation pipeline has no
   deployment stage, deployment service connection, or production secret.
4. **PR experience** — Set the repository's default PR description template to
   `.azuredevops/pull_request_template.md` (or select it when opening a PR). Enable
   work-item linking and configure any required work-item policy.
5. **Environment approvals** — When release pipelines are introduced, create
   protected Azure Pipelines environments for QA, UAT, Preprod, and Production.
   Configure **Pipelines → Environments → Approvals and checks** with named
   approvers, prevent approvers from approving their own deployments where
   supported, and require explicit approval before advancing each gated stage.
   Restrict the release pipeline to approved release artifacts and branches.
6. **Branch maintenance** — Apply the release policy checklist to every new
   `release/*` branch and remove obsolete branches only after their release records
   and retention requirements are satisfied.

Do not configure a pipeline to deploy automatically from `feature/*` or from PR
validation. Build validation and environment deployment approvals are separate
controls.
