import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, ReactiveFormsModule } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformTenantUsage,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-tenant-usage-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './tenant-usage.page.html',
  styleUrl: './tenant-usage.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TenantUsagePage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);
  readonly statusFilter = new FormControl<'active' | 'suspended' | 'closed' | ''>('', {
    nonNullable: true,
  });
  readonly searchFilter = new FormControl('', { nonNullable: true });
  readonly tenants = signal<PlatformTenantUsage[]>([]);
  readonly total = signal(0);
  readonly offset = signal(0);
  readonly readonlyLimit = 25;
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadUsage();
  }

  applyFilters(): void {
    this.offset.set(0);
    this.loadUsage();
  }

  previousPage(): void {
    this.offset.update((offset) => Math.max(0, offset - this.readonlyLimit));
    this.loadUsage();
  }

  nextPage(): void {
    if (this.offset() + this.readonlyLimit < this.total()) {
      this.offset.update((offset) => offset + this.readonlyLimit);
      this.loadUsage();
    }
  }

  private loadUsage(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const status = this.statusFilter.value || undefined;
    this.platformAdministration
      .listTenantUsage(this.offset(), this.readonlyLimit, status, this.searchFilter.value)
      .subscribe({
        next: (page) => {
          this.tenants.set(page.items);
          this.total.set(page.total);
          this.loading.set(false);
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
      : 'Unable to load tenant usage.';
  }
}
