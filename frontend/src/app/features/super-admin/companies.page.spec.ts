import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import {
  PlatformAdministrationService,
  PlatformCompany,
  PlatformCompanyPage,
} from '../../core/tenant/platform-administration.service';
import { CompaniesPage } from './companies.page';

describe('CompaniesPage', () => {
  const company: PlatformCompany = {
    tenantId: 'tenant-1',
    tenantSlug: 'harbor',
    tenantStatus: 'active',
    companyId: 'company-1',
    legalName: 'Harbor Hotels Ltd',
    displayName: 'Harbor Hotels',
    companyStatus: 'active',
    createdAt: '2026-01-15T00:00:00Z',
  };
  const page: PlatformCompanyPage = {
    items: [company],
    total: 1,
    limit: 10,
    offset: 0,
  };
  const platformAdministration = {
    listCompanies: vi.fn().mockReturnValue(of(page)),
    getCompany: vi.fn().mockReturnValue(of(company)),
    updateCompanyStatus: vi
      .fn()
      .mockReturnValue(of({ ...company, tenantStatus: 'suspended', companyStatus: 'disabled' })),
  };
  beforeEach(async () => {
    platformAdministration.listCompanies.mockClear();
    platformAdministration.getCompany.mockClear();
    platformAdministration.updateCompanyStatus.mockClear();
    await TestBed.configureTestingModule({
      imports: [CompaniesPage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('loads companies and provides company details', () => {
    const fixture = TestBed.createComponent(CompaniesPage);
    fixture.detectChanges();

    expect(platformAdministration.listCompanies).toHaveBeenCalledWith({
      offset: 0,
      limit: 10,
    });
    expect(fixture.nativeElement.textContent).toContain('Harbor Hotels');

    fixture.componentInstance.selectCompany(company);
    expect(platformAdministration.getCompany).toHaveBeenCalledWith('tenant-1');
    expect(fixture.componentInstance.selectedCompany()?.companyId).toBe('company-1');
  });

  it('filters the company list and sends audited status updates', () => {
    const fixture = TestBed.createComponent(CompaniesPage);
    const component = fixture.componentInstance;
    fixture.detectChanges();
    component.filterForm.setValue({ search: 'harbor', status: 'active' });

    component.applyFilters();
    expect(platformAdministration.listCompanies).toHaveBeenLastCalledWith({
      offset: 0,
      limit: 10,
      status: 'active',
      search: 'harbor',
    });

    component.selectCompany(company);
    component.actionForm.setValue({ reason: 'Approved temporary suspension' });
    platformAdministration.listCompanies.mockReturnValueOnce(
      of({
        ...page,
        items: [{ ...company, tenantStatus: 'suspended', companyStatus: 'disabled' }],
      }),
    );
    component.changeStatus();

    expect(platformAdministration.updateCompanyStatus).toHaveBeenCalledWith(
      'tenant-1',
      'suspended',
      'Approved temporary suspension',
    );
    expect(component.selectedCompany()?.tenantStatus).toBe('suspended');
    expect(component.successMessage()).toContain('now suspended');
  });
});
