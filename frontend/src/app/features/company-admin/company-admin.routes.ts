import { Routes } from '@angular/router';

export const COMPANY_ADMIN_ROUTES: Routes = [
  {
    path: '',
    title: 'Company dashboard',
    loadComponent: () =>
      import('./company-dashboard.page').then((module) => module.CompanyDashboardPage),
  },
  {
    path: 'team',
    title: 'Company team',
    loadComponent: () => import('./company-home.page').then((module) => module.CompanyHomePage),
  },
  {
    path: 'my-tasks',
    title: 'My assigned tasks',
    loadComponent: () => import('./staff-tasks.page').then((module) => module.StaffTasksPage),
  },
  {
    path: 'profile',
    title: 'Company profile',
    loadComponent: () =>
      import('./company-profile.page').then((module) => module.CompanyProfilePage),
  },
  {
    path: 'website',
    title: 'Public website',
    loadComponent: () =>
      import('./website-builder.page').then((module) => module.WebsiteBuilderPage),
  },
  {
    path: 'properties',
    title: 'Hotel properties',
    loadComponent: () => import('./properties.page').then((module) => module.PropertiesPage),
  },
  {
    path: 'inventory',
    title: 'Room inventory',
    loadComponent: () => import('./inventory.page').then((module) => module.InventoryPage),
  },
  {
    path: 'facilities',
    title: 'Facilities',
    loadComponent: () => import('./facilities.page').then((module) => module.FacilitiesPage),
  },
  {
    path: 'rates',
    title: 'Rate plans',
    loadComponent: () => import('./rates.page').then((module) => module.RatesPage),
  },
  {
    path: 'bookings',
    title: 'Bookings and availability',
    loadComponent: () => import('./bookings.page').then((module) => module.BookingsPage),
  },
  {
    path: 'front-desk',
    title: 'Front desk operations',
    loadComponent: () => import('./front-desk.page').then((module) => module.FrontDeskPage),
  },
  {
    path: 'finance',
    title: 'Financial management',
    loadComponent: () => import('./finance.page').then((module) => module.FinancePage),
  },
  {
    path: 'reports',
    title: 'Company reports',
    loadComponent: () => import('./reports.page').then((module) => module.ReportsPage),
  },
];
