import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  CompanyAdministrationService,
  Property,
} from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-properties-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './properties.page.html',
  styleUrl: './properties.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PropertiesPage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);

  readonly form = new FormGroup({
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(63)],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    timezone: new FormControl('UTC', { nonNullable: true, validators: [Validators.required] }),
    currency: new FormControl('USD', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(3), Validators.maxLength(3)],
    }),
    checkInTime: new FormControl('15:00', { nonNullable: true, validators: [Validators.required] }),
    checkOutTime: new FormControl('11:00', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    addressLine1: new FormControl('', { nonNullable: true }),
    city: new FormControl('', { nonNullable: true }),
    region: new FormControl('', { nonNullable: true }),
    postalCode: new FormControl('', { nonNullable: true }),
    countryCode: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(2)] }),
    status: new FormControl<'active' | 'disabled'>('active', { nonNullable: true }),
  });
  readonly properties = signal<Property[]>([]);
  readonly editingId = signal<string | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadProperties();
  }

  save(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const payload = {
      ...value,
      addressLine1: value.addressLine1 || null,
      city: value.city || null,
      region: value.region || null,
      postalCode: value.postalCode || null,
      countryCode: value.countryCode || null,
    };
    const propertyId = this.editingId();
    this.saving.set(true);
    this.errorMessage.set(null);
    const request = propertyId
      ? this.administration.updateProperty(propertyId, payload)
      : this.administration.createProperty(payload);
    request.subscribe({
      next: (property) => {
        this.successMessage.set(`Property ${property.name} saved.`);
        this.resetForm();
        this.saving.set(false);
        this.loadProperties();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  edit(property: Property): void {
    this.editingId.set(property.id);
    this.form.patchValue({
      slug: property.slug,
      name: property.name,
      timezone: property.timezone,
      currency: property.currency,
      checkInTime: property.checkInTime.slice(0, 5),
      checkOutTime: property.checkOutTime.slice(0, 5),
      addressLine1: property.addressLine1 ?? '',
      city: property.city ?? '',
      region: property.region ?? '',
      postalCode: property.postalCode ?? '',
      countryCode: property.countryCode ?? '',
      status: property.status === 'active' ? 'active' : 'disabled',
    });
  }

  resetForm(): void {
    this.editingId.set(null);
    this.form.reset({
      slug: '',
      name: '',
      timezone: 'UTC',
      currency: 'USD',
      checkInTime: '15:00',
      checkOutTime: '11:00',
      addressLine1: '',
      city: '',
      region: '',
      postalCode: '',
      countryCode: '',
      status: 'active',
    });
  }

  private loadProperties(): void {
    this.loading.set(true);
    this.administration.listProperties().subscribe({
      next: (properties) => {
        this.properties.set(properties);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The property request failed.';
  }
}
