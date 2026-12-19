# Frontend

Angular 21 standalone application with strict TypeScript and lazy-loaded routes.
The application separates core services, admin/public layouts, and feature areas.
The Company Admin workspace includes profile/branding, property, room inventory,
facility, rate-plan, public website builder, and staff screens.

## Requirements

- Node.js 20.19+, 22.12+, or 24+
- npm

## Local development

From `frontend/`:

```powershell
npm ci
npm start
```

The development server is available at `http://localhost:4200`.

## Build and test

```powershell
npm run lint
npm run build
npm test -- --watch=false
```

The public API URL example in `src/environments/environment.example.ts` is documentation for future integration. Do not put secrets in frontend configuration.

## Route foundation

- `/login` displays an informational page until a real authentication API is available.
- `/super-admin` and `/company` use separate admin layouts and lazy-loaded feature routes.
- `/company/profile`, `/company/properties`, `/company/inventory`,
  `/company/facilities`, `/company/rates`, and `/company/website` load Company Admin screens. They
  use external HTML templates, SCSS stylesheets, Bootstrap classes, and typed
  API services.
- `/:tenantSlug` loads the published public website and shared template renderer
  after reserved routes are matched.
- `/not-found` handles unknown paths and invalid tenant slug syntax.

Tenant slug validation is for URL shape only; it is not an authorization or tenant-membership check. The frontend does not implement fake authentication.
