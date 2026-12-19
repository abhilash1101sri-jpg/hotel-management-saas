import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformCompany,
  PlatformCompanyStatus,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-super-admin-companies-page',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule],
  templateUrl: './companies.page.html',
  styleUrl: './companies.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompaniesPage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);

  readonly filterForm = new FormGroup({
    search: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(100)] }),
    status: new FormControl('all', { nonNullable: true }),
  });
  readonly actionForm = new FormGroup({
    reason: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(8), Validators.maxLength(500)],
    }),
  });
  readonly companies = signal<PlatformCompany[]>([]);
  readonly selectedCompany = signal<PlatformCompany | null>(null);
  readonly total = signal(0);
  readonly limit = 10;
  readonly offset = signal(0);
  readonly loading = signal(true);
  readonly detailsLoading = signal(false);
  readonly updatingStatus = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadCompanies();
  }

  applyFilters(): void {
    this.offset.set(0);
    this.loadCompanies();
  }

  previousPage(): void {
    if (this.offset() === 0) {
      return;
    }
    this.offset.update((current) => Math.max(0, current - this.limit));
    this.loadCompanies();
  }

  nextPage(): void {
    if (this.offset() + this.limit >= this.total()) {
      return;
    }
    this.offset.update((current) => current + this.limit);
    this.loadCompanies();
  }

  selectCompany(company: PlatformCompany): void {
    this.detailsLoading.set(true);
    this.errorMessage.set(null);
    this.platformAdministration.getCompany(company.tenantId).subscribe({
      next: (details) => {
        this.selectedCompany.set(details);
        this.actionForm.reset();
        this.detailsLoading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.detailsLoading.set(false);
      },
    });
  }

  changeStatus(): void {
    const company = this.selectedCompany();
    const reason = this.actionForm.controls.reason.value.trim();
    if (
      !company ||
      company.tenantStatus === 'closed' ||
      this.actionForm.invalid ||
      this.updatingStatus()
    ) {
      this.actionForm.markAllAsTouched();
      return;
    }

    const status: 'active' | 'suspended' =
      company.tenantStatus === 'active' ? 'suspended' : 'active';
    this.updatingStatus.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.platformAdministration.updateCompanyStatus(company.tenantId, status, reason).subscribe({
      next: (updatedCompany) => {
        this.selectedCompany.set(updatedCompany);
        this.actionForm.reset();
        this.successMessage.set(
          `${updatedCompany.displayName} is now ${updatedCompany.tenantStatus}.`,
        );
        this.updatingStatus.set(false);
        this.loadCompanies();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.updatingStatus.set(false);
      },
    });
  }

  get canGoPrevious(): boolean {
    return this.offset() > 0;
  }

  get canGoNext(): boolean {
    return this.offset() + this.limit < this.total();
  }

  get firstVisibleRow(): number {
    return this.total() === 0 ? 0 : this.offset() + 1;
  }

  get lastVisibleRow(): number {
    return Math.min(this.offset() + this.limit, this.total());
  }

  private loadCompanies(): void {
    const { search, status } = this.filterForm.getRawValue();
    const statusFilter: PlatformCompanyStatus | undefined =
      status === 'active' || status === 'suspended' || status === 'closed' ? status : undefined;

    this.loading.set(true);
    this.errorMessage.set(null);
    this.platformAdministration
      .listCompanies({
        offset: this.offset(),
        limit: this.limit,
        ...(statusFilter ? { status: statusFilter } : {}),
        ...(search.trim() ? { search: search.trim() } : {}),
      })
      .subscribe({
        next: (page) => {
          this.companies.set(page.items);
          this.total.set(page.total);
          this.loading.set(false);
          const selected = this.selectedCompany();
          if (selected) {
            const refreshed = page.items.find((item) => item.tenantId === selected.tenantId);
            if (refreshed) {
              this.selectedCompany.set(refreshed);
            }
          }
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.loading.set(false);
        },
      });
  }

  private errorMessageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The company request failed. Please try again.';
  }
}
