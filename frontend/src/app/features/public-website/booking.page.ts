import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  AvailabilityOption,
  Booking,
  BookingInput,
  BookingService,
  PublicBookingOption,
} from '../../core/tenant/booking.service';

@Component({
  selector: 'app-public-booking-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './booking.page.html',
  styleUrl: './booking.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PublicBookingPage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly bookingsApi = inject(BookingService);

  readonly form = new FormGroup({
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
    firstName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    lastName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(320)],
    }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(100)] }),
    promotionCode: new FormControl('', { nonNullable: true }),
    paymentMethod: new FormControl<'offline' | ''>('offline', { nonNullable: true }),
  });
  readonly tenantSlug = signal('');
  readonly options = signal<PublicBookingOption[]>([]);
  readonly availability = signal<AvailabilityOption[]>([]);
  readonly hold = signal<{ booking: Booking; token: string } | null>(null);
  readonly confirmedBooking = signal<Booking | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly searching = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);
  private pendingRequestFingerprint: string | null = null;
  private pendingIdempotencyKey: string | null = null;

  ngOnInit(): void {
    this.route.parent?.paramMap.subscribe((params) => {
      const slug = params.get('tenantSlug') ?? '';
      this.tenantSlug.set(slug);
      this.loadOptions(slug);
    });
  }

  propertyOptions(): PublicBookingOption[] {
    return this.uniqueBy(this.options(), (item) => item.propertyId);
  }

  roomTypeOptions(): PublicBookingOption[] {
    const propertyId = this.form.controls.propertyId.value;
    return this.uniqueBy(
      this.options().filter((item) => item.propertyId === propertyId),
      (item) => item.roomTypeId,
    );
  }

  rateOptions(): PublicBookingOption[] {
    const { propertyId, roomTypeId } = this.form.getRawValue();
    return this.options().filter(
      (item) => item.propertyId === propertyId && item.roomTypeId === roomTypeId,
    );
  }

  onPropertyChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.form.patchValue({ propertyId: event.target.value, roomTypeId: '', ratePlanId: '' });
      this.availability.set([]);
    }
  }

  onRoomTypeChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.form.patchValue({ roomTypeId: event.target.value, ratePlanId: '' });
      this.availability.set([]);
    }
  }

  searchAvailability(): void {
    const value = this.form.getRawValue();
    if (!value.propertyId || !value.roomTypeId || !value.checkIn || !value.checkOut) {
      this.form.markAllAsTouched();
      return;
    }
    this.searching.set(true);
    this.errorMessage.set(null);
    this.bookingsApi
      .searchAvailability(this.tenantSlug(), {
        propertyId: value.propertyId,
        roomTypeId: value.roomTypeId,
        checkIn: value.checkIn,
        checkOut: value.checkOut,
        adults: value.adults,
        children: value.children,
        promotionCode: value.promotionCode.trim() || undefined,
      })
      .subscribe({
        next: (result) => {
          this.availability.set(result.options);
          this.searching.set(false);
          if (!result.options.length) {
            this.errorMessage.set('No rooms are available for the selected dates and guests.');
          }
        },
        error: (error: unknown) => {
          this.fail(error);
          this.searching.set(false);
        },
      });
  }

  createHold(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    if (!this.availability().some((option) => option.ratePlanId === value.ratePlanId)) {
      this.errorMessage.set('Search availability and choose a rate before continuing.');
      return;
    }
    const payload: BookingInput = {
      propertyId: value.propertyId,
      roomTypeId: value.roomTypeId,
      ratePlanId: value.ratePlanId,
      checkIn: value.checkIn,
      checkOut: value.checkOut,
      adults: value.adults,
      children: value.children,
      guest: {
        firstName: value.firstName,
        lastName: value.lastName,
        email: value.email,
        phone: value.phone,
      },
      promotionCode: value.promotionCode.trim() || null,
      specialRequests: null,
      paymentMethod: value.paymentMethod || null,
    };
    const fingerprint = JSON.stringify(payload);
    if (fingerprint !== this.pendingRequestFingerprint) {
      this.pendingRequestFingerprint = fingerprint;
      this.pendingIdempotencyKey = crypto.randomUUID();
    }
    this.saving.set(true);
    this.bookingsApi
      .createPublicHold(
        this.tenantSlug(),
        payload,
        this.pendingIdempotencyKey ?? crypto.randomUUID(),
      )
      .subscribe({
        next: (response) => {
          this.pendingRequestFingerprint = null;
          this.pendingIdempotencyKey = null;
          this.hold.set({ booking: response.booking, token: response.confirmationToken });
          this.successMessage.set('Your room is held for 15 minutes. Confirm to complete booking.');
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  confirmHold(): void {
    const hold = this.hold();
    if (!hold || this.saving()) {
      return;
    }
    this.saving.set(true);
    this.bookingsApi
      .confirmPublicBooking(this.tenantSlug(), hold.booking.id, hold.token)
      .subscribe({
        next: (booking) => {
          this.confirmedBooking.set(booking);
          this.hold.set(null);
          this.successMessage.set('Your booking is confirmed.');
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.fail(error);
          this.saving.set(false);
        },
      });
  }

  private loadOptions(slug: string): void {
    if (!slug) {
      this.loading.set(false);
      return;
    }
    this.loading.set(true);
    this.bookingsApi.publicOptions(slug).subscribe({
      next: (options) => {
        this.options.set(options);
        const first = options[0];
        if (first) {
          this.form.patchValue({
            propertyId: first.propertyId,
            roomTypeId: first.roomTypeId,
            ratePlanId: first.ratePlanId,
          });
        }
        this.loading.set(false);
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  private uniqueBy(
    values: PublicBookingOption[],
    getKey: (value: PublicBookingOption) => string,
  ): PublicBookingOption[] {
    const seen = new Set<string>();
    return values.filter((value) => {
      const key = getKey(value);
      if (seen.has(key)) {
        return false;
      }
      seen.add(key);
      return true;
    });
  }

  private fail(error: unknown): void {
    this.errorMessage.set(
      typeof error === 'object' &&
        error !== null &&
        'message' in error &&
        typeof error.message === 'string'
        ? error.message
        : 'We could not complete the booking request.',
    );
    this.loading.set(false);
  }
}
