import {
  ChangeDetectionStrategy,
  Component,
  OnDestroy,
  OnInit,
  inject,
  signal,
} from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription, exhaustMap, take, takeWhile, timer } from 'rxjs';

import {
  CompanyAdministrationService,
  Property,
} from '../../core/tenant/company-administration.service';
import {
  CompanyReportPage,
  CompanyReportType,
  ReportJob,
  ReportingService,
} from '../../core/tenant/reporting.service';

const REPORT_LABELS: Record<CompanyReportType, string> = {
  bookings_daily: 'Daily bookings',
  bookings_monthly: 'Monthly bookings',
  occupancy: 'Occupancy',
  arrivals: 'Arrivals',
  departures: 'Departures',
  revenue: 'Revenue',
  guest_balances: 'Guest balances',
  expenses: 'Expenses',
  payments: 'Payments',
  property_comparison: 'Property comparison',
};

@Component({
  selector: 'app-company-reports-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './reports.page.html',
  styleUrl: './reports.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReportsPage implements OnInit, OnDestroy {
  private readonly administration = inject(CompanyAdministrationService);
  private readonly reportsApi = inject(ReportingService);
  private exportPolling: Subscription | null = null;

  readonly properties = signal<Property[]>([]);
  readonly reportTypes = signal<CompanyReportType[]>([]);
  readonly report = signal<CompanyReportPage | null>(null);
  readonly exportJob = signal<ReportJob | null>(null);
  readonly loading = signal(true);
  readonly reportLoading = signal(false);
  readonly exporting = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);
  readonly pageSize = 25;

  readonly filters = new FormGroup({
    reportType: new FormControl<CompanyReportType | ''>('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    propertyId: new FormControl('', { nonNullable: true }),
    fromDate: new FormControl(this.localDate(), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    throughDate: new FormControl(this.localDate(), {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });

  ngOnDestroy(): void {
    this.exportPolling?.unsubscribe();
  }

  ngOnInit(): void {
    this.reportsApi.capabilities().subscribe({
      next: ({ reportTypes }) => {
        this.reportTypes.set(reportTypes);
        this.administration.listProperties().subscribe({
          next: (properties) => {
            this.properties.set(properties);
            const preferred = reportTypes.includes('bookings_daily')
              ? 'bookings_daily'
              : (reportTypes[0] ?? '');
            this.filters.controls.reportType.setValue(preferred);
            const property = properties.find((item) => item.status === 'active') ?? properties[0];
            this.filters.controls.propertyId.setValue(property?.id ?? '');
            this.loading.set(false);
            if (preferred && (preferred === 'property_comparison' || property)) {
              this.loadReport(0);
            } else if (preferred) {
              this.errorMessage.set('Add a property before running this report.');
            }
          },
          error: (error: unknown) => this.fail(error),
        });
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  reportLabel(reportType: CompanyReportType): string {
    return REPORT_LABELS[reportType];
  }

  columns(): string[] {
    const first = this.report()?.items[0];
    return first ? Object.keys(first) : [];
  }

  displayValue(value: unknown): string {
    if (value === null || value === undefined) {
      return '—';
    }
    if (typeof value === 'object') {
      return JSON.stringify(value);
    }
    return String(value);
  }

  applyFilters(): void {
    if (this.filters.invalid) {
      this.filters.markAllAsTouched();
      return;
    }
    const { fromDate, throughDate } = this.filters.getRawValue();
    if (throughDate < fromDate) {
      this.errorMessage.set('The end date must be on or after the start date.');
      return;
    }
    if (this.dateDifference(fromDate, throughDate) > 365) {
      this.errorMessage.set('Choose a date range of no more than 366 days.');
      return;
    }
    this.loadReport(0);
  }

  previousPage(): void {
    const current = this.report();
    if (current && current.offset > 0) {
      this.loadReport(Math.max(0, current.offset - this.pageSize));
    }
  }

  nextPage(): void {
    const current = this.report();
    if (current && current.offset + current.items.length < current.total) {
      this.loadReport(current.offset + this.pageSize);
    }
  }

  createExport(): void {
    const { reportType, propertyId, fromDate, throughDate } = this.filters.getRawValue();
    if (!reportType || this.exporting()) {
      return;
    }
    this.exporting.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.reportsApi.createExport(reportType, propertyId, fromDate, throughDate).subscribe({
      next: (job) => {
        this.exportJob.set(job);
        this.exporting.set(false);
        this.watchExport(job.id);
      },
      error: (error: unknown) => {
        this.exporting.set(false);
        this.fail(error);
      },
    });
  }

  downloadExport(): void {
    const job = this.exportJob();
    if (!job || job.status !== 'completed') {
      return;
    }
    this.reportsApi.downloadExport(job.id).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `report-${job.id}.csv`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  private loadReport(offset: number): void {
    const { reportType, propertyId, fromDate, throughDate } = this.filters.getRawValue();
    if (!reportType) {
      return;
    }
    this.reportLoading.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.reportsApi
      .report(reportType, propertyId, fromDate, throughDate, this.pageSize, offset)
      .subscribe({
        next: (report) => {
          this.report.set(report);
          this.reportLoading.set(false);
        },
        error: (error: unknown) => {
          this.reportLoading.set(false);
          this.fail(error);
        },
      });
  }

  private watchExport(jobId: string): void {
    this.exportPolling?.unsubscribe();
    this.exportPolling = timer(0, 2000)
      .pipe(
        exhaustMap(() => this.reportsApi.exportStatus(jobId)),
        takeWhile((job) => job.status === 'queued' || job.status === 'processing', true),
        take(31),
      )
      .subscribe({
        next: (job) => {
          this.exportJob.set(job);
          if (job.status === 'completed') {
            this.successMessage.set('Your report is ready to download.');
          } else if (job.status === 'failed') {
            this.errorMessage.set(job.errorMessage ?? 'The report export failed.');
          }
        },
        error: (error: unknown) => this.fail(error),
        complete: () => {
          const job = this.exportJob();
          if (job && (job.status === 'queued' || job.status === 'processing')) {
            this.successMessage.set(
              'The export is still processing. You can wait here and retry shortly.',
            );
          }
        },
      });
  }

  private dateDifference(start: string, end: string): number {
    return (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000;
  }

  private localDate(): string {
    const now = new Date();
    const offset = now.getTimezoneOffset() * 60_000;
    return new Date(now.getTime() - offset).toISOString().slice(0, 10);
  }

  private fail(error: unknown): void {
    this.errorMessage.set(
      typeof error === 'object' &&
        error !== null &&
        'message' in error &&
        typeof error.message === 'string'
        ? error.message
        : 'The reports request failed.',
    );
    this.loading.set(false);
    this.reportLoading.set(false);
  }
}
