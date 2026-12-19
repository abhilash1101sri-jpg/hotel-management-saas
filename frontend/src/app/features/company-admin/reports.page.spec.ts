import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';
import { ReportingService } from '../../core/tenant/reporting.service';
import { ReportsPage } from './reports.page';

describe('ReportsPage', () => {
  const administration = {
    listProperties: vi
      .fn()
      .mockReturnValue(of([{ id: 'property-1', name: 'Grand Hotel', status: 'active' }])),
  };
  const reporting = {
    capabilities: vi.fn().mockReturnValue(of({ reportTypes: [] })),
    report: vi.fn().mockReturnValue(
      of({
        reportType: 'bookings_daily',
        items: [],
        total: 0,
        limit: 25,
        offset: 0,
        fromDate: '2026-01-01',
        throughDate: '2026-01-01',
      }),
    ),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    reporting.capabilities.mockReturnValue(of({ reportTypes: [] }));
    await TestBed.configureTestingModule({
      imports: [ReportsPage],
      providers: [
        provideRouter([]),
        { provide: CompanyAdministrationService, useValue: administration },
        { provide: ReportingService, useValue: reporting },
      ],
    }).compileComponents();
  });

  it('does not request report data when no report permission is granted', () => {
    const fixture = TestBed.createComponent(ReportsPage);
    fixture.detectChanges();

    expect(reporting.report).not.toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('does not have permission');
  });

  it('requests a first page when report capabilities are available', () => {
    reporting.capabilities.mockReturnValue(of({ reportTypes: ['bookings_daily'] }));
    const fixture = TestBed.createComponent(ReportsPage);
    fixture.detectChanges();

    expect(reporting.report).toHaveBeenCalledWith(
      'bookings_daily',
      'property-1',
      expect.any(String),
      expect.any(String),
      25,
      0,
    );
  });
});
