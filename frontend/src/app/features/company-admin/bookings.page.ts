import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { forkJoin } from 'rxjs';

import {
  Booking,
  BookingHistory,
  BookingHistoryResponse,
  BookingService,
  BookingStatus,
  GuestInput,
  Promotion,
} from '../../core/tenant/booking.service';
import {
  CompanyAdministrationService,
  Property,
  RatePlan,
  RoomType,
} from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-bookings-page',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule],
  templateUrl: './bookings.page.html',
  styleUrl: './bookings.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BookingsPage implements OnInit {
  private readonly bookingsApi = inject(BookingService);
  private readonly administration = inject(CompanyAdministrationService);

  readonly bookingForm = new FormGroup({
    propertyId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    roomTypeId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    ratePlanId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    checkIn: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    checkOut: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    adults: new FormControl(1, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(100)],
    }),
    children: new FormControl(0, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(100)],
    }),
    source: new FormControl<'admin' | 'walk_in' | 'phone'>('admin', { nonNullable: true }),
    initialStatus: new FormControl<'pending' | 'confirmed'>('confirmed', { nonNullable: true }),
    promotionCode: new FormControl('', { nonNullable: true }),
    specialRequests: new FormControl('', { nonNullable: true }),
  });
  readonly guestForm = new FormGroup({
    firstName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    lastName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    email: new FormControl('', { nonNullable: true, validators: [Validators.email] }),
    phone: new FormControl('', { nonNullable: true }),
  });
  readonly promotionForm = new FormGroup({
    code: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    discountType: new FormControl<'percentage' | 'fixed'>('percentage', { nonNullable: true }),
    discountValue: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^\d{1,10}(?:\.\d{1,2})?$/)],
    }),
  });
  readonly taxForm = new FormGroup({
    taxRate: new FormControl('0', {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(100)],
    }),
  });
  readonly paymentForm = new FormGroup({
    amount: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.min(0.01),
        Validators.pattern(/^\d{1,10}(?:\.\d{1,2})?$/),
      ],
    }),
    reference: new FormControl('', { nonNullable: true }),
  });
  readonly properties = signal<Property[]>([]);
  readonly roomTypes = signal<RoomType[]>([]);
  readonly ratePlans = signal<RatePlan[]>([]);
  readonly bookings = signal<Booking[]>([]);
  readonly guests = signal<
    Array<{
      id: string;
      firstName: string;
      lastName: string;
      email: string | null;
      phone: string | null;
    }>
  >([]);
  readonly promotions = signal<Promotion[]>([]);
  readonly availability = signal<
    Array<{
      ratePlanId: string;
      ratePlanName: string;
      roomTypeId: string;
      roomTypeName: string;
      availableRooms: number;
      currency: string;
      roomAmount: string;
      taxAmount: string;
      discountAmount: string;
      totalAmount: string;
    }>
  >([]);
  readonly history = signal<BookingHistory[]>([]);
  readonly historySummary = signal<BookingHistoryResponse | null>(null);
  readonly selectedPropertyId = signal('');
  readonly selectedBooking = signal<Booking | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly searching = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);
  private pendingBookingFingerprint: string | null = null;
  private pendingBookingKey: string | null = null;
  private pendingPaymentFingerprint: string | null = null;
  private pendingPaymentKey: string | null = null;

  ngOnInit(): void {
    this.administration.listProperties().subscribe({
      next: (properties) => {
        this.properties.set(properties);
        const firstProperty = properties[0];
        if (!firstProperty) {
          this.loading.set(false);
          return;
        }
        this.selectPropertyId(firstProperty.id);
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  onPropertyChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.selectPropertyId(event.target.value);
    }
  }

  selectPropertyId(propertyId: string): void {
    this.selectedPropertyId.set(propertyId);
    this.bookingForm.controls.propertyId.setValue(propertyId);
    const property = this.properties().find((item) => item.id === propertyId);
    this.taxForm.controls.taxRate.setValue(property?.taxRate ?? '0');
    this.bookingForm.controls.roomTypeId.setValue('');
    this.bookingForm.controls.ratePlanId.setValue('');
    this.availability.set([]);
    this.loading.set(true);
    forkJoin({
      roomTypes: this.administration.listRoomTypes(propertyId),
      ratePlans: this.administration.listRatePlans(),
      bookings: this.bookingsApi.listBookings(propertyId),
      guests: this.bookingsApi.listGuests(propertyId),
      promotions: this.bookingsApi.listPromotions(propertyId),
    }).subscribe({
      next: (result) => {
        this.roomTypes.set(result.roomTypes);
        this.ratePlans.set(result.ratePlans);
        this.bookings.set(result.bookings.items);
        this.guests.set(result.guests);
        this.promotions.set(result.promotions);
        this.loading.set(false);
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  ratePlansForRoomType(): RatePlan[] {
    const roomTypeId = this.bookingForm.controls.roomTypeId.value;
    return this.ratePlans().filter(
      (plan) => plan.roomTypeId === roomTypeId && plan.status === 'active',
    );
  }

  searchAvailability(): void {
    const value = this.bookingForm.getRawValue();
    if (!value.propertyId || !value.checkIn || !value.checkOut) {
      this.bookingForm.markAllAsTouched();
      return;
    }
    this.searching.set(true);
    this.errorMessage.set(null);
    this.bookingsApi
      .searchCompanyAvailability({
        propertyId: value.propertyId,
        ...(value.roomTypeId ? { roomTypeId: value.roomTypeId } : {}),
        checkIn: value.checkIn,
        checkOut: value.checkOut,
        adults: value.adults,
        children: value.children,
        promotionCode: value.promotionCode.trim() || undefined,
      })
      .subscribe({
        next: (response) => {
          this.availability.set(response.options);
          this.searching.set(false);
          if (!response.options.length) {
            this.errorMessage.set('No rooms match those dates and occupancy.');
          }
        },
        error: (error: unknown) => {
          this.fail(error);
          this.searching.set(false);
        },
      });
  }

  createBooking(): void {
    if (this.bookingForm.invalid || this.guestForm.invalid || this.saving()) {
      this.bookingForm.markAllAsTouched();
      this.guestForm.markAllAsTouched();
      return;
    }
    const booking = this.bookingForm.getRawValue();
    const guest = this.guestForm.getRawValue();
    if (
      !this.availability().some(
        (option) =>
          option.roomTypeId === booking.roomTypeId &&
          option.ratePlanId === booking.ratePlanId &&
          option.availableRooms > 0,
      )
    ) {
      this.errorMessage.set('Search availability and select a currently available rate first.');
      return;
    }
    const payload = {
      propertyId: booking.propertyId,
      roomTypeId: booking.roomTypeId,
      ratePlanId: booking.ratePlanId,
      checkIn: booking.checkIn,
      checkOut: booking.checkOut,
      adults: booking.adults,
      children: booking.children,
      guest: this.normalizeGuest(guest),
      promotionCode: booking.promotionCode.trim() || null,
      specialRequests: booking.specialRequests.trim() || null,
      paymentMethod: null,
      source: booking.source,
      initialStatus: booking.initialStatus,
    } as const;
    const fingerprint = JSON.stringify(payload);
    if (fingerprint !== this.pendingBookingFingerprint) {
      this.pendingBookingFingerprint = fingerprint;
      this.pendingBookingKey = crypto.randomUUID();
    }
    this.saving.set(true);
    this.errorMessage.set(null);
    this.bookingsApi
      .createAdminBooking(
        {
          ...payload,
        },
        this.pendingBookingKey ?? crypto.randomUUID(),
      )
      .subscribe({
        next: (created) => {
          this.pendingBookingFingerprint = null;
          this.pendingBookingKey = null;
          this.successMessage.set(`Booking ${created.bookingCode} created.`);
          this.saving.set(false);
          this.selectedBooking.set(created);
          this.selectPropertyId(booking.propertyId);
          this.guestForm.reset({ firstName: '', lastName: '', email: '', phone: '' });
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  changeStatus(booking: Booking, status: BookingStatus): void {
    this.saving.set(true);
    this.bookingsApi
      .changeStatus(booking.id, status, status === 'CANCELLED' ? 'Cancelled by staff.' : null)
      .subscribe({
        next: (updated) => {
          this.selectedBooking.set(updated);
          this.successMessage.set(`Booking ${updated.bookingCode} is ${updated.status}.`);
          this.saving.set(false);
          this.selectPropertyId(this.selectedPropertyId());
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  showHistory(booking: Booking, preparePayment = false): void {
    this.selectedBooking.set(booking);
    this.history.set([]);
    this.historySummary.set(null);
    this.bookingsApi.getHistory(booking.id).subscribe({
      next: (response) => {
        this.selectedBooking.set(response.booking);
        this.history.set(response.history);
        this.historySummary.set(response);
        if (preparePayment) {
          this.paymentForm.controls.amount.setValue(response.outstandingBalance);
        }
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  prepareOfflinePayment(booking: Booking): void {
    this.showHistory(booking, true);
  }

  recordOfflinePayment(booking: Booking): void {
    const value = this.paymentForm.getRawValue();
    const outstandingBalance = this.historySummary()?.outstandingBalance;
    if (
      this.paymentForm.invalid ||
      this.saving() ||
      !outstandingBalance ||
      Number(value.amount) > Number(outstandingBalance)
    ) {
      if (outstandingBalance && Number(value.amount) > Number(outstandingBalance)) {
        this.errorMessage.set(
          `Payment amount cannot exceed the outstanding balance of ${outstandingBalance} ${booking.currency}.`,
        );
      }
      this.paymentForm.markAllAsTouched();
      return;
    }
    const fingerprint = JSON.stringify({
      bookingId: booking.id,
      amount: value.amount,
      reference: value.reference,
    });
    if (fingerprint !== this.pendingPaymentFingerprint) {
      this.pendingPaymentFingerprint = fingerprint;
      this.pendingPaymentKey = crypto.randomUUID();
    }
    this.saving.set(true);
    this.bookingsApi
      .recordOfflinePayment(
        booking.id,
        value.amount,
        value.reference,
        this.pendingPaymentKey ?? crypto.randomUUID(),
      )
      .subscribe({
        next: () => {
          this.pendingPaymentFingerprint = null;
          this.pendingPaymentKey = null;
          this.successMessage.set(
            `Offline payment for ${booking.bookingCode} recorded as received.`,
          );
          this.paymentForm.reset({ amount: '', reference: '' });
          this.saving.set(false);
          this.showHistory(booking);
          this.bookingsApi.listBookings(this.selectedPropertyId()).subscribe({
            next: (result) => this.bookings.set(result.items),
            error: (error: unknown) => this.fail(error),
          });
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  saveTaxRate(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId || this.taxForm.invalid) {
      this.taxForm.markAllAsTouched();
      return;
    }
    this.saving.set(true);
    this.bookingsApi.updateTaxRate(propertyId, this.taxForm.controls.taxRate.value).subscribe({
      next: (result) => {
        this.properties.update((items) =>
          items.map((property) =>
            property.id === propertyId ? { ...property, taxRate: result.taxRate } : property,
          ),
        );
        this.successMessage.set('Property tax rate saved.');
        this.saving.set(false);
      },
      error: (error: unknown) => {
        this.fail(error);
        this.saving.set(false);
      },
    });
  }

  createPromotion(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId || this.promotionForm.invalid || this.saving()) {
      this.promotionForm.markAllAsTouched();
      return;
    }
    const value = this.promotionForm.getRawValue();
    this.saving.set(true);
    this.bookingsApi
      .createPromotion(propertyId, {
        code: value.code,
        discountType: value.discountType,
        discountValue: value.discountValue,
      })
      .subscribe({
        next: () => {
          this.successMessage.set('Promotion code saved.');
          this.promotionForm.reset({ code: '', discountType: 'percentage', discountValue: '' });
          this.bookingsApi.listPromotions(propertyId).subscribe({
            next: (promotions) => this.promotions.set(promotions),
            error: (error: unknown) => this.fail(error),
          });
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  togglePromotion(promotion: Promotion): void {
    this.bookingsApi
      .updatePromotion(
        promotion.propertyId,
        promotion.id,
        promotion.status === 'active' ? 'disabled' : 'active',
      )
      .subscribe({
        next: (updated) =>
          this.promotions.update((items) =>
            items.map((item) => (item.id === updated.id ? updated : item)),
          ),
        error: (error: unknown) => this.fail(error),
      });
  }

  createGuest(): void {
    if (this.guestForm.invalid || this.saving()) {
      this.guestForm.markAllAsTouched();
      return;
    }
    this.saving.set(true);
    this.bookingsApi
      .createGuest(this.selectedPropertyId(), this.normalizeGuest(this.guestForm.getRawValue()))
      .subscribe({
        next: () => {
          this.successMessage.set('Guest profile saved.');
          this.guestForm.reset({ firstName: '', lastName: '', email: '', phone: '' });
          this.bookingsApi.listGuests(this.selectedPropertyId()).subscribe({
            next: (guests) => this.guests.set(guests),
            error: (error: unknown) => this.fail(error),
          });
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  canCancel(booking: Booking): boolean {
    return ['HELD', 'PENDING', 'CONFIRMED'].includes(booking.status);
  }

  canRecordOfflinePayment(): boolean {
    const balance = this.historySummary()?.outstandingBalance;
    return balance !== undefined && Number(balance) > 0;
  }

  private normalizeGuest(guest: GuestInput): GuestInput {
    return { ...guest, email: guest.email.trim(), phone: guest.phone.trim() };
  }

  private fail(error: unknown): void {
    this.errorMessage.set(
      typeof error === 'object' &&
        error !== null &&
        'message' in error &&
        typeof error.message === 'string'
        ? error.message
        : 'The booking request failed.',
    );
    this.loading.set(false);
  }
}
