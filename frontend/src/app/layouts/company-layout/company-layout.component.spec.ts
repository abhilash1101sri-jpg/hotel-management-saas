import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { FinanceService } from '../../core/tenant/finance.service';
import { FrontDeskService } from '../../core/tenant/front-desk.service';
import { ReportingService } from '../../core/tenant/reporting.service';
import { CompanyLayoutComponent } from './company-layout.component';

describe('CompanyLayoutComponent permissions', () => {
  const frontDesk = {
    capabilities: vi.fn().mockReturnValue(of({ permissions: [] })),
  };
  const finance = {
    capabilities: vi.fn().mockReturnValue(of({ permissions: [] })),
  };
  const reporting = {
    capabilities: vi.fn().mockReturnValue(of({ reportTypes: [] })),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    frontDesk.capabilities.mockReturnValue(of({ permissions: [] }));
    finance.capabilities.mockReturnValue(of({ permissions: [] }));
    reporting.capabilities.mockReturnValue(of({ reportTypes: [] }));
    await TestBed.configureTestingModule({
      imports: [CompanyLayoutComponent],
      providers: [
        provideRouter([]),
        { provide: FrontDeskService, useValue: frontDesk },
        { provide: FinanceService, useValue: finance },
        { provide: ReportingService, useValue: reporting },
      ],
    }).compileComponents();
  });

  it('hides the front-desk navigation link without operational permissions', () => {
    const fixture = TestBed.createComponent(CompanyLayoutComponent);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).not.toContain('Front desk');
  });

  it('shows the front-desk navigation link when any front-desk capability is granted', () => {
    frontDesk.capabilities.mockReturnValue(of({ permissions: ['housekeeping.manage'] }));
    const fixture = TestBed.createComponent(CompanyLayoutComponent);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Front desk');
  });

  it('shows only assigned tasks for operational staff roles', () => {
    frontDesk.capabilities.mockReturnValue(of({ permissions: ['housekeeping.task.update'] }));
    const fixture = TestBed.createComponent(CompanyLayoutComponent);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('My assigned tasks');
    expect(fixture.nativeElement.textContent).not.toContain('Company profile');
    expect(fixture.nativeElement.textContent).not.toContain('Front desk');
    expect(fixture.componentInstance.navigationTitle()).toBe('Staff workspace');
    expect(fixture.nativeElement.querySelector('aside').getAttribute('aria-label')).toBe(
      'Staff workspace menu',
    );
  });

  it('shows the finance navigation link only when a finance capability is granted', () => {
    finance.capabilities.mockReturnValue(of({ permissions: ['finance.read'] }));
    const fixture = TestBed.createComponent(CompanyLayoutComponent);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Financial management');
  });

  it('shows reports only when at least one report capability is granted', () => {
    reporting.capabilities.mockReturnValue(of({ reportTypes: ['bookings_daily'] }));
    const fixture = TestBed.createComponent(CompanyLayoutComponent);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Reports');
  });
});
