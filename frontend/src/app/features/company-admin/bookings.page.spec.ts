import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { Booking, BookingHistoryResponse, BookingService } from '../../core/tenant/booking.service';
import {
  CompanyAdministrationService,
  Property,
} from '../../core/tenant/company-administration.service';
import { BookingsPage } from './bookings.page';

describe('BookingsPage payment history', () => {
  const administration = {
    listProperties: vi.fn().mockReturnValue(of([])),
  };
  const bookings = {
    getHistory: vi.fn(),
  };
  const booking: Booking = {
    id: 'booking-id',
    bookingCode: 'HB-TEST',
    propertyId: 'property-id',
    guestId: 'guest-id',
    guestName: 'Guest Example',
    guestEmail: null,
    status: 'CONFIRMED',
    source: 'admin',
    paymentMethod: 'offline',
    checkIn: '2026-12-10',
    checkOut: '2026-12-12',
    adults: 2,
    children: 0,
    currency: 'USD',
    roomAmount: '100.00',
    taxAmount: '10.00',
    discountAmount: '10.00',
    totalAmount: '100.00',
    promotionCode: null,
    holdExpiresAt: null,
    createdAt: '2026-12-01T10:00:00Z',
  };
  const historyResponse: BookingHistoryResponse = {
    booking,
    history: [],
    paymentHistory: [
      {
        id: 'payment-id',
        eventType: 'payment',
        amount: '75.00',
        currency: 'USD',
        provider: 'offline',
        providerReference: 'receipt-123',
        status: 'succeeded',
        occurredAt: '2026-12-02T10:00:00Z',
        reason: null,
      },
    ],
    paidTotal: '75.00',
    outstandingBalance: '25.00',
  };
  const property: Property = {
    id: 'property-id',
    slug: 'test-property',
    name: 'Test Property',
    timezone: 'UTC',
    currency: 'USD',
    taxRate: '10.00',
    checkInTime: '15:00',
    checkOutTime: '11:00',
    status: 'active',
    addressLine1: null,
    addressLine2: null,
    city: null,
    region: null,
    postalCode: null,
    countryCode: null,
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    administration.listProperties.mockReturnValue(of([]));
    bookings.getHistory.mockReturnValue(of(historyResponse));
    await TestBed.configureTestingModule({
      imports: [BookingsPage],
      providers: [
        { provide: CompanyAdministrationService, useValue: administration },
        { provide: BookingService, useValue: bookings },
      ],
    }).compileComponents();
  });

  it('prefills the outstanding amount and displays prior payments and balance', () => {
    const fixture = TestBed.createComponent(BookingsPage);
    fixture.detectChanges();

    fixture.componentInstance.properties.set([property]);
    fixture.componentInstance.loading.set(false);
    fixture.componentInstance.prepareOfflinePayment(booking);
    fixture.detectChanges();

    expect(fixture.componentInstance.paymentForm.controls.amount.value).toBe('25.00');
    expect(fixture.nativeElement.textContent).toContain('Paid (net of refunds)');
    expect(fixture.nativeElement.textContent).toContain('75.00 USD');
    expect(fixture.nativeElement.textContent).toContain('Outstanding');
    expect(fixture.nativeElement.textContent).toContain('25.00 USD');
    expect(fixture.nativeElement.textContent).toContain('receipt-123');
    expect(fixture.nativeElement.querySelector('#offline-amount').max).toBe('25.00');
  });
});
