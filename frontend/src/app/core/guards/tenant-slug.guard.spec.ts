import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  Router,
  RouterStateSnapshot,
  provideRouter,
} from '@angular/router';
import { tenantSlugGuard } from './tenant-slug.guard';

describe('tenantSlugGuard', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideRouter([])],
    });
  });

  it('accepts a lowercase slug with hyphens', () => {
    const route = new ActivatedRouteSnapshot();
    route.params = { tenantSlug: 'harbor-hotel' };
    const state: RouterStateSnapshot = { url: '/harbor-hotel', root: route };

    expect(TestBed.runInInjectionContext(() => tenantSlugGuard(route, state))).toBe(true);
  });

  it('redirects malformed slugs to the not-found route', () => {
    const route = new ActivatedRouteSnapshot();
    route.params = { tenantSlug: 'Not A Slug' };
    const state: RouterStateSnapshot = { url: '/Not A Slug', root: route };

    const result = TestBed.runInInjectionContext(() => tenantSlugGuard(route, state));

    expect(result).toEqual(TestBed.inject(Router).createUrlTree(['/not-found']));
  });
});
