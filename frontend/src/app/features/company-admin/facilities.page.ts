import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  CompanyAdministrationService,
  Facility,
  Property,
  PropertyFacility,
} from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-facilities-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './facilities.page.html',
  styleUrl: './facilities.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FacilitiesPage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);

  readonly form = new FormGroup({
    code: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    description: new FormControl('', { nonNullable: true }),
  });
  readonly properties = signal<Property[]>([]);
  readonly facilities = signal<Facility[]>([]);
  readonly assignedFacilities = signal<PropertyFacility[]>([]);
  readonly selectedPropertyId = signal('');
  readonly editingId = signal<string | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.administration.listProperties().subscribe({
      next: (properties) => {
        this.properties.set(properties);
        if (properties.length) {
          this.selectedPropertyId.set(properties[0].id);
        }
        this.loadData();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  selectProperty(event: Event): void {
    const target = event.target;
    if (target instanceof HTMLSelectElement) {
      this.selectedPropertyId.set(target.value);
      this.loadAssignments();
    }
  }

  save(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const facilityId = this.editingId();
    const request = facilityId
      ? this.administration.updateFacility(facilityId, {
          name: value.name,
          description: value.description || null,
        })
      : this.administration.createFacility({
          code: value.code,
          name: value.name,
          description: value.description || null,
        });
    this.saving.set(true);
    request.subscribe({
      next: (facility) => {
        this.successMessage.set(`Facility ${facility.name} saved.`);
        this.resetForm();
        this.saving.set(false);
        this.loadFacilities();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  edit(facility: Facility): void {
    this.editingId.set(facility.id);
    this.form.patchValue({
      code: facility.code,
      name: facility.name,
      description: facility.description ?? '',
    });
  }

  resetForm(): void {
    this.editingId.set(null);
    this.form.reset({ code: '', name: '', description: '' });
  }

  isAssigned(facilityId: string): boolean {
    return this.assignedFacilities().some((item) => item.facility.id === facilityId);
  }

  assign(facility: Facility): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId) {
      return;
    }
    this.saving.set(true);
    this.administration.assignFacility(propertyId, facility.id, {}).subscribe({
      next: () => {
        this.successMessage.set(`${facility.name} assigned to the property.`);
        this.saving.set(false);
        this.loadAssignments();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  unassign(facility: Facility): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId) {
      return;
    }
    this.saving.set(true);
    this.administration.unassignFacility(propertyId, facility.id).subscribe({
      next: () => {
        this.successMessage.set(`${facility.name} removed from the property.`);
        this.saving.set(false);
        this.loadAssignments();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  private loadData(): void {
    this.loading.set(true);
    this.administration.listFacilities().subscribe({
      next: (facilities) => {
        this.facilities.set(facilities);
        this.loadAssignments();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private loadFacilities(): void {
    this.administration.listFacilities().subscribe({
      next: (facilities) => this.facilities.set(facilities),
      error: (error: unknown) => this.errorMessage.set(this.messageFrom(error)),
    });
  }

  private loadAssignments(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId) {
      this.assignedFacilities.set([]);
      this.loading.set(false);
      return;
    }
    this.administration.listPropertyFacilities(propertyId).subscribe({
      next: (assignments) => {
        this.assignedFacilities.set(assignments);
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
      : 'The facilities request failed.';
  }
}
