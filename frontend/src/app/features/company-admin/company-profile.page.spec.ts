import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';
import { CompanyProfilePage } from './company-profile.page';

describe('CompanyProfilePage', () => {
  const company = {
    id: 'company-1',
    legalName: 'Harbor Hospitality Ltd',
    displayName: 'Harbor Hotels',
    taxIdentifier: null,
    billingEmail: null,
    logoUrl: null,
    brandPrimaryColor: '#174B84',
    brandAccentColor: '#E8A23A',
  };
  const administration = {
    getCompanyProfile: vi.fn().mockReturnValue(of(company)),
    updateCompanyProfile: vi.fn().mockReturnValue(of(company)),
  };

  beforeEach(async () => {
    administration.getCompanyProfile.mockClear();
    administration.updateCompanyProfile.mockClear();
    await TestBed.configureTestingModule({
      imports: [CompanyProfilePage],
      providers: [{ provide: CompanyAdministrationService, useValue: administration }],
    }).compileComponents();
  });

  it('loads the company profile into the editable form', () => {
    const fixture = TestBed.createComponent(CompanyProfilePage);
    fixture.detectChanges();

    expect(administration.getCompanyProfile).toHaveBeenCalled();
    expect(fixture.componentInstance.form.controls.displayName.value).toBe('Harbor Hotels');
    expect(fixture.nativeElement.textContent).toContain('Company profile');
  });

  it('saves branding and profile fields through the typed administration service', () => {
    const fixture = TestBed.createComponent(CompanyProfilePage);
    fixture.detectChanges();
    fixture.componentInstance.form.patchValue({ displayName: 'Harbor Collection' });

    fixture.componentInstance.save();

    expect(administration.updateCompanyProfile).toHaveBeenCalledWith(
      expect.objectContaining({ displayName: 'Harbor Collection', logoUrl: null }),
    );
    expect(fixture.componentInstance.successMessage()).toBe('Company profile saved.');
  });
});
