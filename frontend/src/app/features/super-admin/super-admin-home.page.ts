import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';

import {
  ProvisionedTenant,
  TenantAdministrationService,
} from '../../core/tenant/tenant-administration.service';
import {
  PlatformAdministrationService,
  PlatformDashboardStats,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-super-admin-home-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './super-admin-home.page.html',
  styleUrl: './super-admin-home.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SuperAdminHomePage implements OnInit {
  private readonly administration = inject(TenantAdministrationService);
  private readonly platformAdministration = inject(PlatformAdministrationService);

  readonly provisionForm = new FormGroup({
    tenantSlug: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.minLength(3),
        Validators.maxLength(63),
        Validators.pattern(/^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/),
      ],
    }),
    legalName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    displayName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    ownerEmail: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(320)],
    }),
    ownerDisplayName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(200)],
    }),
    temporaryPassword: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(12), Validators.maxLength(1024)],
    }),
    reason: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(8), Validators.maxLength(500)],
    }),
  });
  readonly busy = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly createdTenant = signal<ProvisionedTenant | null>(null);
  readonly dashboardLoading = signal(true);
  readonly dashboardError = signal<string | null>(null);
  readonly dashboard = signal<PlatformDashboardStats | null>(null);

  ngOnInit(): void {
    this.loadDashboard();
  }

  createTenant(): void {
    if (this.provisionForm.invalid || this.busy()) {
      this.provisionForm.markAllAsTouched();
      return;
    }

    const { reason, ...payload } = this.provisionForm.getRawValue();
    this.busy.set(true);
    this.errorMessage.set(null);
    this.createdTenant.set(null);
    this.administration.provisionTenant(payload, reason).subscribe({
      next: (tenant) => {
        this.createdTenant.set(tenant);
        this.provisionForm.controls.temporaryPassword.reset();
        this.busy.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(
          typeof error === 'object' &&
            error !== null &&
            'message' in error &&
            typeof error.message === 'string'
            ? error.message
            : 'Tenant creation failed. Please try again.',
        );
        this.busy.set(false);
      },
    });
  }

  private loadDashboard(): void {
    this.dashboardLoading.set(true);
    this.dashboardError.set(null);
    this.platformAdministration.getDashboard().subscribe({
      next: (stats) => {
        this.dashboard.set(stats);
        this.dashboardLoading.set(false);
      },
      error: (error: unknown) => {
        this.dashboardError.set(this.errorMessageFrom(error));
        this.dashboardLoading.set(false);
      },
    });
  }

  private errorMessageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The platform dashboard could not be loaded.';
  }
}
