import { Routes } from '@angular/router';

export const PUBLIC_WEBSITE_ROUTES: Routes = [
  {
    path: 'staff-login',
    title: 'Staff sign in',
    loadComponent: () => import('../auth/login.page').then((module) => module.LoginPage),
  },
  {
    path: 'property/:propertyId/room/:roomTypeId',
    title: 'Room details',
    loadComponent: () => import('./room-detail.page').then((module) => module.PublicRoomDetailPage),
  },
  {
    path: 'property/:propertyId',
    title: 'Property details',
    loadComponent: () =>
      import('./property-detail.page').then((module) => module.PublicPropertyDetailPage),
  },
  {
    path: 'book',
    title: 'Book your stay',
    loadComponent: () => import('./booking.page').then((module) => module.PublicBookingPage),
  },
  {
    path: '',
    pathMatch: 'full',
    title: 'Hotel Website',
    loadComponent: () => import('./tenant-site.page').then((module) => module.TenantSitePage),
  },
];
