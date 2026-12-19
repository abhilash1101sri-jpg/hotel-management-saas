import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { PlatformAdministrationService } from '../../core/tenant/platform-administration.service';
import { PlatformReportsPage } from './platform-reports.page';

describe('PlatformReportsPage', () => {
  const platformAdministration = {
    getPlatformReport: vi.fn().mockReturnValue(
      of({
        tenantCount: 3,
        activeTenantCount: 2,
        companyCount: 3,
        activeCompanyCount: 2,
        suspendedCompanyCount: 1,
        propertyCount: 5,
        roomCount: 12,
        guestCount: 8,
        bookingCount: 7,
        subscriptionCount: 2,
        bookingsByStatus: [{ key: 'confirmed', count: 7 }],
        subscriptionsByStatus: [{ key: 'active', count: 2 }],
      }),
    ),
  };

  beforeEach(async () => {
    platformAdministration.getPlatformReport.mockClear();
    await TestBed.configureTestingModule({
      imports: [PlatformReportsPage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('loads aggregates and applies check-in date filters', () => {
    const fixture = TestBed.createComponent(PlatformReportsPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Bookings by status');

    page.filters.setValue({ startDate: '2026-01-01', endDate: '2026-01-31' });
    page.applyFilters();

    expect(platformAdministration.getPlatformReport).toHaveBeenLastCalledWith(
      '2026-01-01',
      '2026-01-31',
    );
    expect(fixture.nativeElement.textContent).toContain('7');
  });

  it('rejects a backwards date range without requesting a report', () => {
    const fixture = TestBed.createComponent(PlatformReportsPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    platformAdministration.getPlatformReport.mockClear();
    page.filters.setValue({ startDate: '2026-02-01', endDate: '2026-01-01' });

    page.applyFilters();

    expect(platformAdministration.getPlatformReport).not.toHaveBeenCalled();
    expect(page.errorMessage()).toContain('on or after');
  });
});
