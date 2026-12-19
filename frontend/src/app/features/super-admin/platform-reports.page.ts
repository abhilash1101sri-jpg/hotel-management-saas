import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformReport,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-platform-reports-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './platform-reports.page.html',
  styleUrl: './platform-reports.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PlatformReportsPage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);
  readonly filters = new FormGroup({
    startDate: new FormControl('', { nonNullable: true }),
    endDate: new FormControl('', { nonNullable: true }),
  });
  readonly report = signal<PlatformReport | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadReport();
  }

  applyFilters(): void {
    const { startDate, endDate } = this.filters.getRawValue();
    if (startDate && endDate && endDate < startDate) {
      this.errorMessage.set('The end date must be on or after the start date.');
      return;
    }
    this.loadReport();
  }

  private loadReport(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const { startDate, endDate } = this.filters.getRawValue();
    this.platformAdministration
      .getPlatformReport(startDate || undefined, endDate || undefined)
      .subscribe({
        next: (report) => {
          this.report.set(report);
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
      : 'Unable to load platform reports.';
  }
}
