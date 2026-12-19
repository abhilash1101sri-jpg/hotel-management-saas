import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { forkJoin } from 'rxjs';

import {
  CompanyAdministrationService,
  Property,
  RateCalendarEntry,
  RatePlan,
  RoomType,
} from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-rates-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './rates.page.html',
  styleUrl: './rates.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RatesPage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);

  readonly ratePlanForm = new FormGroup({
    roomTypeId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    code: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    currency: new FormControl('USD', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(3), Validators.maxLength(3)],
    }),
    refundable: new FormControl(false, { nonNullable: true }),
    status: new FormControl<'active' | 'disabled'>('active', { nonNullable: true }),
  });
  readonly calendarForm = new FormGroup({
    stayDate: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    amount: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.maxLength(13),
        Validators.pattern(/^\d{1,10}(?:\.\d{1,2})?$/),
      ],
    }),
    minimumStay: new FormControl('', { nonNullable: true }),
    isClosed: new FormControl(false, { nonNullable: true }),
  });
  readonly properties = signal<Property[]>([]);
  readonly roomTypes = signal<RoomType[]>([]);
  readonly ratePlans = signal<RatePlan[]>([]);
  readonly selectedRatePlan = signal<RatePlan | null>(null);
  readonly calendar = signal<RateCalendarEntry[]>([]);
  readonly editingRatePlanId = signal<string | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.administration.listProperties().subscribe({
      next: (properties) => {
        this.properties.set(properties);
        const typeRequests = properties.map((property) =>
          this.administration.listRoomTypes(property.id),
        );
        if (!typeRequests.length) {
          this.loadPlans([]);
          return;
        }
        forkJoin(typeRequests).subscribe({
          next: (groups) => this.loadPlans(groups.flat()),
          error: (error: unknown) => {
            this.errorMessage.set(this.messageFrom(error));
            this.loading.set(false);
          },
        });
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  propertyName(propertyId: string): string {
    return this.properties().find((property) => property.id === propertyId)?.name ?? 'Property';
  }

  saveRatePlan(): void {
    if (this.ratePlanForm.invalid || this.saving()) {
      this.ratePlanForm.markAllAsTouched();
      return;
    }
    const value = this.ratePlanForm.getRawValue();
    const ratePlanId = this.editingRatePlanId();
    const request = ratePlanId
      ? this.administration.updateRatePlan(ratePlanId, {
          name: value.name,
          refundable: value.refundable,
          status: value.status,
        })
      : this.administration.createRatePlan({
          roomTypeId: value.roomTypeId,
          code: value.code,
          name: value.name,
          currency: value.currency,
          refundable: value.refundable,
        });
    this.saving.set(true);
    request.subscribe({
      next: (plan) => {
        this.successMessage.set(`Rate plan ${plan.name} saved.`);
        this.selectedRatePlan.set(plan);
        this.resetRatePlan();
        this.saving.set(false);
        this.loadPlans(this.roomTypes());
        this.loadCalendar(plan.id);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  editRatePlan(plan: RatePlan): void {
    this.editingRatePlanId.set(plan.id);
    this.ratePlanForm.patchValue({
      roomTypeId: plan.roomTypeId,
      code: plan.code,
      name: plan.name,
      currency: plan.currency,
      refundable: plan.refundable,
      status: plan.status,
    });
  }

  resetRatePlan(): void {
    this.editingRatePlanId.set(null);
    this.ratePlanForm.reset({
      roomTypeId: '',
      code: '',
      name: '',
      currency: 'USD',
      refundable: false,
      status: 'active',
    });
  }

  selectPlan(plan: RatePlan): void {
    this.selectedRatePlan.set(plan);
    this.loadCalendar(plan.id);
  }

  saveCalendarEntry(): void {
    const plan = this.selectedRatePlan();
    if (!plan || this.calendarForm.invalid || this.saving()) {
      this.calendarForm.markAllAsTouched();
      return;
    }
    const value = this.calendarForm.getRawValue();
    const minimumStay = value.minimumStay ? Number(value.minimumStay) : null;
    if (minimumStay !== null && (!Number.isInteger(minimumStay) || minimumStay < 1)) {
      this.calendarForm.controls.minimumStay.setErrors({ min: true });
      return;
    }
    this.saving.set(true);
    this.administration
      .setRateCalendar(plan.id, value.stayDate, {
        amount: value.amount,
        minimumStay,
        isClosed: value.isClosed,
      })
      .subscribe({
        next: () => {
          this.successMessage.set(`Rate saved for ${value.stayDate}.`);
          this.saving.set(false);
          this.loadCalendar(plan.id);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.messageFrom(error));
          this.saving.set(false);
        },
      });
  }

  private loadPlans(roomTypes: RoomType[]): void {
    this.roomTypes.set(roomTypes);
    this.administration.listRatePlans().subscribe({
      next: (plans) => {
        this.ratePlans.set(plans);
        const selected = this.selectedRatePlan();
        if (selected) {
          const current = plans.find((plan) => plan.id === selected.id) ?? null;
          this.selectedRatePlan.set(current);
          if (current) {
            this.loadCalendar(current.id);
          }
        }
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private loadCalendar(ratePlanId: string): void {
    this.administration.listRateCalendar(ratePlanId).subscribe({
      next: (entries) => this.calendar.set(entries),
      error: (error: unknown) => this.errorMessage.set(this.messageFrom(error)),
    });
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The rate-plan request failed.';
  }
}
