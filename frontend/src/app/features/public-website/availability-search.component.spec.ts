import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';

import { BookingService } from '../../core/tenant/booking.service';
import { PublicAvailabilitySearchComponent } from './availability-search.component';

describe('PublicAvailabilitySearchComponent', () => {
  const rate = {
    ratePlanId: 'rate-1',
    ratePlanName: 'Flexible',
    roomTypeId: 'room-1',
    roomTypeName: 'Garden Suite',
    availableRooms: 2,
    currency: 'USD',
    roomAmount: '300.00',
    taxAmount: '30.00',
    discountAmount: '0.00',
    totalAmount: '330.00',
  };
  const bookings = {
    searchAvailability: vi.fn().mockReturnValue(of({ propertyId: 'property-1', options: [rate] })),
  };

  beforeEach(async () => {
    bookings.searchAvailability.mockClear();
    await TestBed.configureTestingModule({
      imports: [PublicAvailabilitySearchComponent],
      providers: [{ provide: BookingService, useValue: bookings }],
    }).compileComponents();
  });

  it('shows server-priced options for the selected dates and room type', () => {
    const fixture = TestBed.createComponent(PublicAvailabilitySearchComponent);
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.componentRef.setInput('propertyId', 'property-1');
    fixture.componentRef.setInput('roomTypeId', 'room-1');
    fixture.componentInstance.form.setValue({
      checkIn: '2026-12-20',
      checkOut: '2026-12-22',
      adults: 2,
      children: 0,
    });

    fixture.componentInstance.search();

    expect(bookings.searchAvailability).toHaveBeenCalledWith('harbor-house', {
      propertyId: 'property-1',
      roomTypeId: 'room-1',
      checkIn: '2026-12-20',
      checkOut: '2026-12-22',
      adults: 2,
      children: 0,
    });
    expect(fixture.componentInstance.optionsFor('room-1')).toEqual([rate]);
  });

  it('does not request rates when check-out is not after check-in', () => {
    const fixture = TestBed.createComponent(PublicAvailabilitySearchComponent);
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.componentRef.setInput('propertyId', 'property-1');
    fixture.componentInstance.form.patchValue({
      checkIn: '2026-12-20',
      checkOut: '2026-12-20',
    });

    fixture.componentInstance.search();

    expect(bookings.searchAvailability).not.toHaveBeenCalled();
    expect(fixture.componentInstance.errorMessage()).toContain('Check-out must be after');
  });
});
