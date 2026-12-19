import { Routes } from '@angular/router';
import { tenantSlugGuard } from './core/guards/tenant-slug.guard';
import { passwordChangeGuard } from './core/guards/password-change.guard';
import { superAdminGuard } from './core/guards/super-admin.guard';

export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    title: 'Hotel management platform',
    loadComponent: () =>
      import('./features/marketing/marketing-home.page').then((module) => module.MarketingHomePage),
  },
  {
    path: 'login',
    loadComponent: () =>
      import('./layouts/auth-layout/auth-layout.component').then(
        (module) => module.AuthLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadComponent: () =>
          import('./features/auth/login.page').then((module) => module.LoginPage),
      },
    ],
  },
  {
    path: 'change-password',
    loadComponent: () =>
      import('./layouts/auth-layout/auth-layout.component').then(
        (module) => module.AuthLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadComponent: () =>
          import('./features/auth/change-password.page').then(
            (module) => module.ChangePasswordPage,
          ),
      },
    ],
  },
  {
    path: 'forgot-password',
    loadComponent: () =>
      import('./layouts/auth-layout/auth-layout.component').then(
        (module) => module.AuthLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadComponent: () =>
          import('./features/auth/forgot-password.page').then(
            (module) => module.ForgotPasswordPage,
          ),
      },
    ],
  },
  {
    path: 'reset-password',
    loadComponent: () =>
      import('./layouts/auth-layout/auth-layout.component').then(
        (module) => module.AuthLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadComponent: () =>
          import('./features/auth/reset-password.page').then((module) => module.ResetPasswordPage),
      },
    ],
  },
  {
    path: 'workspaces',
    canActivate: [passwordChangeGuard],
    title: 'Choose a company',
    loadComponent: () =>
      import('./features/auth/workspaces.page').then((module) => module.WorkspacesPage),
  },
  {
    path: 'super-admin',
    canActivate: [superAdminGuard],
    loadComponent: () =>
      import('./layouts/super-admin-layout/super-admin-layout.component').then(
        (module) => module.SuperAdminLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadChildren: () =>
          import('./features/super-admin/super-admin.routes').then(
            (module) => module.SUPER_ADMIN_ROUTES,
          ),
      },
    ],
  },
  {
    path: 'company',
    canActivate: [passwordChangeGuard],
    loadComponent: () =>
      import('./layouts/company-layout/company-layout.component').then(
        (module) => module.CompanyLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadChildren: () =>
          import('./features/company-admin/company-admin.routes').then(
            (module) => module.COMPANY_ADMIN_ROUTES,
          ),
      },
    ],
  },
  {
    path: 'not-found',
    loadComponent: () =>
      import('./features/not-found/not-found.page').then((module) => module.NotFoundPage),
  },
  {
    path: ':tenantSlug',
    canActivate: [tenantSlugGuard],
    loadComponent: () =>
      import('./layouts/public-layout/public-layout.component').then(
        (module) => module.PublicLayoutComponent,
      ),
    children: [
      {
        path: '',
        loadChildren: () =>
          import('./features/public-website/public-website.routes').then(
            (module) => module.PUBLIC_WEBSITE_ROUTES,
          ),
      },
    ],
  },
  { path: '**', redirectTo: 'not-found' },
];
