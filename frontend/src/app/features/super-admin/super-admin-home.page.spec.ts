import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { TenantAdministrationService } from '../../core/tenant/tenant-administration.service';
import { PlatformAdministrationService } from '../../core/tenant/platform-administration.service';
import { SuperAdminHomePage } from './super-admin-home.page';

describe('SuperAdminHomePage', () => {
  const administration = {
    provisionTenant: vi.fn().mockReturnValue(
      of({
        tenantId: 'tenant-1',
        tenantSlug: 'harbor',
        companyId: 'company-1',
        ownerUserId: 'user-1',
      }),
    ),
  };
  const platformAdministration = {
    getDashboard: vi.fn().mockReturnValue(
      of({
        tenantsTotal: 7,
        tenantsActive: 6,
        tenantsSuspended: 1,
        companiesTotal: 7,
        companiesActive: 6,
        propertiesTotal: 12,
        bookingsTotal: 45,
        subscriptionsActive: 6,
      }),
    ),
  };

  beforeEach(async () => {
    platformAdministration.getDashboard.mockClear();
    administration.provisionTenant.mockClear();
    await TestBed.configureTestingModule({
      imports: [SuperAdminHomePage],
      providers: [
        provideRouter([]),
        { provide: TenantAdministrationService, useValue: administration },
        { provide: PlatformAdministrationService, useValue: platformAdministration },
      ],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('creates a tenant with the administrative reason', () => {
    const fixture = TestBed.createComponent(SuperAdminHomePage);
    const page = fixture.componentInstance;
    page.provisionForm.setValue({
      tenantSlug: 'harbor',
      legalName: 'Harbor Hotels Ltd',
      displayName: 'Harbor Hotels',
      ownerEmail: 'owner@example.test',
      ownerDisplayName: 'Hotel Owner',
      temporaryPassword: 'temporary-password-1',
      reason: 'Approved customer onboarding',
    });

    page.createTenant();

    expect(administration.provisionTenant).toHaveBeenCalledWith(
      {
        tenantSlug: 'harbor',
        legalName: 'Harbor Hotels Ltd',
        displayName: 'Harbor Hotels',
        ownerEmail: 'owner@example.test',
        ownerDisplayName: 'Hotel Owner',
        temporaryPassword: 'temporary-password-1',
      },
      'Approved customer onboarding',
    );
    expect(page.createdTenant()?.tenantId).toBe('tenant-1');
    expect(page.provisionForm.controls.temporaryPassword.value).toBe('');
  });

  it('loads real platform dashboard statistics', () => {
    const fixture = TestBed.createComponent(SuperAdminHomePage);
    fixture.detectChanges();

    expect(platformAdministration.getDashboard).toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('Platform dashboard');
    expect(fixture.nativeElement.textContent).toContain('45');
    expect(fixture.nativeElement.textContent).toContain('Subscriptions');
  });

  it('shows an error when the platform dashboard request fails', () => {
    platformAdministration.getDashboard.mockReturnValueOnce(
      throwError(() => new Error('Platform administrator access is required.')),
    );
    const fixture = TestBed.createComponent(SuperAdminHomePage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'Platform administrator access is required.',
    );
  });

  it('does not submit invalid tenant slugs', () => {
    const fixture = TestBed.createComponent(SuperAdminHomePage);
    const page = fixture.componentInstance;
    page.provisionForm.setValue({
      tenantSlug: 'invalid slug',
      legalName: 'Harbor Hotels Ltd',
      displayName: 'Harbor Hotels',
      ownerEmail: 'owner@example.test',
      ownerDisplayName: 'Hotel Owner',
      temporaryPassword: 'temporary-password-1',
      reason: 'Approved customer onboarding',
    });

    page.createTenant();

    expect(administration.provisionTenant).not.toHaveBeenCalled();
  });
});
