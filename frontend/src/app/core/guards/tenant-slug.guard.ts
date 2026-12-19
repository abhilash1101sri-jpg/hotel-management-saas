import { CanActivateFn, Router } from '@angular/router';
import { inject } from '@angular/core';

const TENANT_SLUG_PATTERN = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

export const tenantSlugGuard: CanActivateFn = (route) => {
  const tenantSlug = route.paramMap.get('tenantSlug');

  if (tenantSlug !== null && TENANT_SLUG_PATTERN.test(tenantSlug)) {
    return true;
  }

  return inject(Router).createUrlTree(['/not-found']);
};
