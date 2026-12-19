import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformSubscriptionPlan,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-subscription-plans-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './subscription-plans.page.html',
  styleUrl: './subscription-plans.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SubscriptionPlansPage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);

  readonly planForm = new FormGroup({
    code: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.minLength(2),
        Validators.maxLength(50),
        Validators.pattern(/^[a-zA-Z0-9][a-zA-Z0-9-]*$/),
      ],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(100)],
    }),
    currency: new FormControl('USD', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[A-Za-z]{3}$/)],
    }),
    price: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^\d+(\.\d{1,2})?$/)],
    }),
    billingInterval: new FormControl<'monthly' | 'annual'>('monthly', { nonNullable: true }),
    featureLimits: new FormControl('{"properties": 1, "rooms": 50}', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    reason: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(8), Validators.maxLength(500)],
    }),
  });
  readonly plans = signal<PlatformSubscriptionPlan[]>([]);
  readonly total = signal(0);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadPlans();
  }

  createVersion(): void {
    if (this.planForm.invalid || this.saving()) {
      this.planForm.markAllAsTouched();
      return;
    }

    const values = this.planForm.getRawValue();
    const limits = this.parseFeatureLimits(values.featureLimits);
    if (!limits) {
      this.errorMessage.set(
        'Feature limits must be a JSON object of non-negative numbers or booleans.',
      );
      return;
    }

    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.platformAdministration
      .createSubscriptionPlanVersion(
        {
          code: values.code.trim().toLowerCase(),
          name: values.name.trim(),
          currency: values.currency.trim().toUpperCase(),
          price: values.price,
          billingInterval: values.billingInterval,
          featureLimits: limits,
        },
        values.reason.trim(),
      )
      .subscribe({
        next: (plan) => {
          this.successMessage.set(`${plan.name} version ${plan.version} was created.`);
          this.planForm.reset({
            code: '',
            name: '',
            currency: 'USD',
            price: '',
            billingInterval: 'monthly',
            featureLimits: '{"properties": 1, "rooms": 50}',
            reason: '',
          });
          this.saving.set(false);
          this.loadPlans();
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.saving.set(false);
        },
      });
  }

  togglePlan(plan: PlatformSubscriptionPlan): void {
    const reason = this.planForm.controls.reason.value.trim();
    if (reason.length < 8 || this.saving()) {
      this.planForm.controls.reason.markAsTouched();
      this.errorMessage.set('Enter an administrative reason of at least 8 characters.');
      return;
    }

    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.platformAdministration
      .setSubscriptionPlanActive(plan.id, !plan.isActive, reason)
      .subscribe({
        next: (updatedPlan) => {
          this.successMessage.set(
            `${updatedPlan.name} version ${updatedPlan.version} is now ${
              updatedPlan.isActive ? 'active' : 'inactive'
            }.`,
          );
          this.planForm.controls.reason.reset();
          this.saving.set(false);
          this.loadPlans();
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.saving.set(false);
        },
      });
  }

  private loadPlans(): void {
    this.loading.set(true);
    this.platformAdministration.listSubscriptionPlans(0, 100).subscribe({
      next: (page) => {
        this.plans.set(page.items);
        this.total.set(page.total);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private parseFeatureLimits(value: string): Record<string, number | boolean> | null {
    let parsed: unknown;
    try {
      parsed = JSON.parse(value);
    } catch {
      return null;
    }

    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      return null;
    }
    const entries = Object.entries(parsed);
    if (entries.length > 64) {
      return null;
    }
    const featureLimits: Record<string, number | boolean> = {};
    for (const [key, limit] of entries) {
      if (
        !key.trim() ||
        !(
          typeof limit === 'boolean' ||
          (typeof limit === 'number' && Number.isInteger(limit) && limit >= 0)
        )
      ) {
        return null;
      }
      featureLimits[key] = limit;
    }
    return featureLimits;
  }

  private errorMessageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The subscription plan request failed. Please try again.';
  }
}
