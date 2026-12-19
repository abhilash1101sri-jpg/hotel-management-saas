import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import { AvailabilityOption, BookingService } from '../../core/tenant/booking.service';

function dateInputValue(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

@Component({
  selector: 'app-public-availability-search',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './availability-search.component.html',
  styleUrl: './availability-search.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PublicAvailabilitySearchComponent {
  private readonly bookings = inject(BookingService);
  readonly tenantSlug = input.required<string>();
  readonly propertyId = input.required<string>();
  readonly roomTypeId = input<string | null>(null);

  private readonly today = new Date();
  readonly minDate = dateInputValue(this.today);
  readonly form = new FormGroup({
    checkIn: new FormControl(this.minDate, {
      nonNullable: true,
      validators: [Validators.required],
    }),
    checkOut: new FormControl(dateInputValue(new Date(this.today.getTime() + 86400000)), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    adults: new FormControl(1, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(100)],
    }),
    children: new FormControl(0, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0), Validators.max(100)],
    }),
  });
  readonly options = signal<AvailabilityOption[]>([]);
  readonly searching = signal(false);
  readonly searched = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly nights = computed(() => {
    const value = this.form.getRawValue();
    return Math.round((Date.parse(value.checkOut) - Date.parse(value.checkIn)) / 86400000);
  });

  optionsFor(roomTypeId: string): AvailabilityOption[] {
    return this.options().filter((option) => option.roomTypeId === roomTypeId);
  }

  search(): void {
    const value = this.form.getRawValue();
    this.errorMessage.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    if (this.nights() < 1) {
      this.errorMessage.set('Check-out must be after check-in.');
      return;
    }

    this.searching.set(true);
    this.searched.set(false);
    this.bookings
      .searchAvailability(this.tenantSlug(), {
        propertyId: this.propertyId(),
        roomTypeId: this.roomTypeId() ?? undefined,
        checkIn: value.checkIn,
        checkOut: value.checkOut,
        adults: value.adults,
        children: value.children,
      })
      .subscribe({
        next: (result) => {
          this.options.set(result.options);
          this.searched.set(true);
          this.searching.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(
            typeof error === 'object' &&
              error !== null &&
              'message' in error &&
              typeof error.message === 'string'
              ? error.message
              : 'Availability could not be checked. Please try again.',
          );
          this.searching.set(false);
        },
      });
  }
}
