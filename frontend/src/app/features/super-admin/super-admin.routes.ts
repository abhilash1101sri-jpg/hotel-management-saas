import { Routes } from '@angular/router';

export const SUPER_ADMIN_ROUTES: Routes = [
  {
    path: '',
    pathMatch: 'full',
    title: 'Super Admin',
    loadComponent: () =>
      import('./super-admin-home.page').then((module) => module.SuperAdminHomePage),
  },
  {
    path: 'companies',
    title: 'Companies',
    loadComponent: () => import('./companies.page').then((module) => module.CompaniesPage),
  },
  {
    path: 'subscription-plans',
    title: 'Subscription plans',
    loadComponent: () =>
      import('./subscription-plans.page').then((module) => module.SubscriptionPlansPage),
  },
  {
    path: 'website-templates',
    title: 'Website templates',
    loadComponent: () =>
      import('./website-templates.page').then((module) => module.WebsiteTemplatesPage),
  },
  {
    path: 'tenant-usage',
    title: 'Tenant usage',
    loadComponent: () => import('./tenant-usage.page').then((module) => module.TenantUsagePage),
  },
  {
    path: 'reports',
    title: 'Platform reports',
    loadComponent: () =>
      import('./platform-reports.page').then((module) => module.PlatformReportsPage),
  },
  {
    path: 'audit-logs',
    title: 'Audit logs',
    loadComponent: () => import('./audit-logs.page').then((module) => module.AuditLogsPage),
  },
];
