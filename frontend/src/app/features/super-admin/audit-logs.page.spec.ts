import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { PlatformAdministrationService } from '../../core/tenant/platform-administration.service';
import { AuditLogsPage } from './audit-logs.page';

describe('AuditLogsPage', () => {
  const platformAdministration = {
    listAuditEvents: vi.fn().mockReturnValue(
      of({
        items: [
          {
            id: 'event-1',
            userId: 'user-1',
            action: 'platform.company_status_changed',
            requestId: 'request-1',
            details: { reason: 'Approved change' },
            occurredAt: '2026-01-15T12:00:00Z',
          },
        ],
        total: 1,
        limit: 25,
        offset: 0,
      }),
    ),
  };

  beforeEach(async () => {
    platformAdministration.listAuditEvents.mockClear();
    await TestBed.configureTestingModule({
      imports: [AuditLogsPage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('lists audit events and filters by action and actor', () => {
    const fixture = TestBed.createComponent(AuditLogsPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('platform.company_status_changed');
    expect(fixture.nativeElement.textContent).toContain('Approved change');

    page.filters.setValue({
      action: 'platform.company_status_changed',
      userId: 'user-1',
    });
    page.applyFilters();

    expect(platformAdministration.listAuditEvents).toHaveBeenLastCalledWith(
      0,
      25,
      'platform.company_status_changed',
      'user-1',
    );
  });
});
