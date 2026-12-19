import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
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
    guests: vi.fn().mockReturnValue(of([])),
    bookings: vi.fn().mockReturnValue(of([])),
    payments: vi.fn().mockReturnValue(of([])),
    invoices: vi.fn().mockReturnValue(of([])),
    expenseCategories: vi.fn().mockReturnValue(of([])),
    expenses: vi.fn().mockReturnValue(of([])),
    addAdjustment: vi.fn().mockReturnValue(of({})),
    ledger: vi.fn().mockReturnValue(
      of({
        guestId: 'guest-1',
        currency: 'INR',
        debitTotal: '0',
        creditTotal: '0',
        balance: '0',
        items: [],
      }),
    ),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    finance.capabilities.mockReturnValue(of({ permissions: [] }));
    administration.listProperties.mockReturnValue(of([]));
    await TestBed.configureTestingModule({
      imports: [FinancePage],
      providers: [
        { provide: CompanyAdministrationService, useValue: administration },
        { provide: FinanceService, useValue: finance },
        provideRouter([]),
      ],
    }).compileComponents();
  });

  it('does not request property financial data without finance read permission', () => {
    const fixture = TestBed.createComponent(FinancePage);
    fixture.detectChanges();

    expect(administration.listProperties).not.toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('finance read permission');
  });

  it('selects debit by default in the account adjustment dropdown', () => {
    finance.capabilities.mockReturnValue(of({ permissions: ['finance.read', 'finance.manage'] }));
    finance.guests.mockReturnValue(
      of([{ id: 'guest-1', firstName: 'Test', lastName: 'Guest', email: null }]),
    );
    administration.listProperties.mockReturnValue(
      of([
        {
          id: 'property-1',
          slug: 'hotel',
          name: 'Hotel',
          timezone: 'Asia/Kolkata',
          currency: 'INR',
          taxRate: '0',
          checkInTime: '15:00',
          checkOutTime: '11:00',
          status: 'active',
          addressLine1: null,
          addressLine2: null,
          city: null,
          region: null,
          postalCode: null,
          countryCode: null,
        },
      ]),
    );

    const fixture = TestBed.createComponent(FinancePage);
    fixture.detectChanges();

    const direction = fixture.nativeElement.querySelector(
      '#adjustment-direction',
    ) as HTMLSelectElement;
    expect(direction.value).toBe('debit');
    expect(fixture.componentInstance.adjustmentForm.controls.direction.value).toBe('debit');
  });

  it('shows the normalized API error message when an adjustment fails', () => {
    const apiMessage = 'The adjustment conflicts with an existing ledger posting.';
    finance.addAdjustment.mockReturnValue(
      throwError(() => ({ status: 409, message: apiMessage, code: 'CONFLICT' })),
    );
    const fixture = TestBed.createComponent(FinancePage);
    const page = fixture.componentInstance;
    page.propertyId.set('property-1');
    page.selectedGuestId.set('guest-1');
    page.adjustmentForm.setValue({
      amount: '25.00',
      direction: 'debit',
      reason: 'Correcting a charge',
    });

    page.addAdjustment();
    fixture.detectChanges();

    expect(page.errorMessage()).toBe(apiMessage);
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain(apiMessage);
  });
});
