import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-profile-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './company-profile.page.html',
  styleUrl: './company-profile.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompanyProfilePage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);

  readonly form = new FormGroup({
    legalName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    displayName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    taxIdentifier: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(250)],
    }),
    billingEmail: new FormControl('', {
      nonNullable: true,
      validators: [Validators.email, Validators.maxLength(320)],
    }),
    logoUrl: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(2048)] }),
    brandPrimaryColor: new FormControl('#174B84', { nonNullable: true }),
    brandAccentColor: new FormControl('#E8A23A', { nonNullable: true }),
  });
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.administration.getCompanyProfile().subscribe({
      next: (company) => {
        this.form.patchValue({
          legalName: company.legalName,
          displayName: company.displayName,
          taxIdentifier: company.taxIdentifier ?? '',
          billingEmail: company.billingEmail ?? '',
          logoUrl: company.logoUrl ?? '',
          brandPrimaryColor: company.brandPrimaryColor ?? '#174B84',
          brandAccentColor: company.brandAccentColor ?? '#E8A23A',
        });
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  save(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    const value = this.form.getRawValue();
    this.administration
      .updateCompanyProfile({
        legalName: value.legalName,
        displayName: value.displayName,
        taxIdentifier: value.taxIdentifier || null,
        billingEmail: value.billingEmail || null,
        logoUrl: value.logoUrl || null,
        brandPrimaryColor: value.brandPrimaryColor,
        brandAccentColor: value.brandAccentColor,
      })
      .subscribe({
        next: (company) => {
          this.form.patchValue({
            legalName: company.legalName,
            displayName: company.displayName,
            taxIdentifier: company.taxIdentifier ?? '',
            billingEmail: company.billingEmail ?? '',
            logoUrl: company.logoUrl ?? '',
            brandPrimaryColor: company.brandPrimaryColor ?? '#174B84',
            brandAccentColor: company.brandAccentColor ?? '#E8A23A',
          });
          this.successMessage.set('Company profile saved.');
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.messageFrom(error));
          this.saving.set(false);
        },
      });
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The company profile request failed.';
  }
}
