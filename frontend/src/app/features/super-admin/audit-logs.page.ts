import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformAuditEvent,
} from '../../core/tenant/platform-administration.service';

@Component({
  selector: 'app-audit-logs-page',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule],
  templateUrl: './audit-logs.page.html',
  styleUrl: './audit-logs.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AuditLogsPage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);
  readonly filters = new FormGroup({
    action: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(100)],
    }),
    userId: new FormControl('', { nonNullable: true }),
  });
  readonly events = signal<PlatformAuditEvent[]>([]);
  readonly total = signal(0);
  readonly offset = signal(0);
  readonly readonlyLimit = 25;
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadEvents();
  }

  applyFilters(): void {
    if (this.filters.invalid) {
      this.filters.markAllAsTouched();
      return;
    }
    this.offset.set(0);
    this.loadEvents();
  }

  previousPage(): void {
    this.offset.update((offset) => Math.max(0, offset - this.readonlyLimit));
    this.loadEvents();
  }

  nextPage(): void {
    if (this.offset() + this.readonlyLimit < this.total()) {
      this.offset.update((offset) => offset + this.readonlyLimit);
      this.loadEvents();
    }
  }

  formatDetails(details: Record<string, unknown>): string {
    return JSON.stringify(details);
  }

  private loadEvents(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const { action, userId } = this.filters.getRawValue();
    this.platformAdministration
      .listAuditEvents(this.offset(), this.readonlyLimit, action, userId)
      .subscribe({
        next: (page) => {
          this.events.set(page.items);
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
      : 'Unable to load audit events.';
  }
}
