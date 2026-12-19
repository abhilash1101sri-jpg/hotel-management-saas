import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { routes } from './app.routes';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('reserves known application routes before the tenant slug route', () => {
    const paths = routes.map((route) => route.path);
    const tenantRouteIndex = paths.indexOf(':tenantSlug');

    expect(paths.slice(0, tenantRouteIndex)).toEqual([
      '',
      'login',
      'change-password',
      'forgot-password',
      'reset-password',
      'workspaces',
      'super-admin',
      'company',
      'not-found',
    ]);
  });

  it('shows the marketing home page at the platform root', () => {
    expect(routes[0].path).toBe('');
    expect(routes[0].redirectTo).toBeUndefined();
    expect(routes[0].loadComponent).toBeDefined();
  });
});
