import { TestBed } from '@angular/core/testing';
import { TenantContextService } from './tenant-context.service';

describe('TenantContextService', () => {
  let service: TenantContextService;

  beforeEach(() => {
    service = TestBed.inject(TenantContextService);
  });

  it('exposes tenant context as read-only signal state', () => {
    expect(service.tenantSlug()).toBeNull();

    service.setTenantSlug('harbor-hotel');

    expect(service.tenantSlug()).toBe('harbor-hotel');
  });

  it('clears tenant context when no tenant is active', () => {
    service.setTenantSlug('harbor-hotel');
    service.setTenantSlug(null);

    expect(service.tenantSlug()).toBeNull();
  });
});
