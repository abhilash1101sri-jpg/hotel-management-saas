import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';
import { FinanceService } from '../../core/tenant/finance.service';
import { FinancePage } from './finance.page';

describe('FinancePage', () => {
  const administration = {
    listProperties: vi.fn().mockReturnValue(of([])),
  };
  const finance = {
    capabilities: vi.fn().mockReturnValue(of({ permissions: [] })),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    finance.capabilities.mockReturnValue(of({ permissions: [] }));
    await TestBed.configureTestingModule({
      imports: [FinancePage],
      providers: [
        { provide: CompanyAdministrationService, useValue: administration },
        { provide: FinanceService, useValue: finance },
      ],
    }).compileComponents();
  });

  it('does not request property financial data without finance read permission', () => {
    const fixture = TestBed.createComponent(FinancePage);
    fixture.detectChanges();

    expect(administration.listProperties).not.toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('finance read permission');
  });
});
