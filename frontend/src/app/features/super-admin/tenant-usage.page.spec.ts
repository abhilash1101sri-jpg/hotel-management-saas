import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { PlatformAdministrationService } from '../../core/tenant/platform-administration.service';
import { TenantUsagePage } from './tenant-usage.page';

describe('TenantUsagePage', () => {
  const platformAdministration = {
    listTenantUsage: vi.fn().mockReturnValue(
      of({
        items: [
          {
            tenantId: 'tenant-1',
            tenantSlug: 'harbor',
            tenantStatus: 'active',
            companyCount: 1,
            propertyCount: 2,
            bookingCount: 8,
            activeSubscriptionCount: 1,
          },
        ],
        total: 1,
        limit: 25,
        offset: 0,
      }),
    ),
  };

  beforeEach(async () => {
    platformAdministration.listTenantUsage.mockClear();
    await TestBed.configureTestingModule({
      imports: [TenantUsagePage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('loads real usage data and applies tenant filters', () => {
    const fixture = TestBed.createComponent(TenantUsagePage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('harbor');
    expect(fixture.nativeElement.textContent).toContain('8');

    page.statusFilter.setValue('active');
    page.searchFilter.setValue('harbor');
    page.applyFilters();

    expect(platformAdministration.listTenantUsage).toHaveBeenLastCalledWith(
      0,
      25,
      'active',
      'harbor',
    );
  });
});
