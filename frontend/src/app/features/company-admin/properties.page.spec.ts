import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';
import { PropertiesPage } from './properties.page';

describe('PropertiesPage', () => {
  const administration = {
    listProperties: vi.fn().mockReturnValue(of([])),
    createProperty: vi.fn().mockReturnValue(
      of({
        id: 'property-1',
        slug: 'harbor-hotel',
        name: 'Harbor Hotel',
        timezone: 'America/New_York',
        currency: 'USD',
        checkInTime: '15:00:00',
        checkOutTime: '11:00:00',
        status: 'active',
        addressLine1: null,
        addressLine2: null,
        city: null,
        region: null,
        postalCode: null,
        countryCode: null,
      }),
    ),
    updateProperty: vi.fn(),
  };

  beforeEach(async () => {
    administration.listProperties.mockClear();
    administration.createProperty.mockClear();
    await TestBed.configureTestingModule({
      imports: [PropertiesPage],
      providers: [{ provide: CompanyAdministrationService, useValue: administration }],
    }).compileComponents();
  });

  it('creates a property with the configured timezone and check-in/out times', () => {
    const fixture = TestBed.createComponent(PropertiesPage);
    fixture.detectChanges();
    fixture.componentInstance.form.patchValue({
      slug: 'harbor-hotel',
      name: 'Harbor Hotel',
      timezone: 'America/New_York',
      checkInTime: '15:30',
      checkOutTime: '10:30',
    });

    fixture.componentInstance.save();

    expect(administration.createProperty).toHaveBeenCalledWith(
      expect.objectContaining({
        slug: 'harbor-hotel',
        timezone: 'America/New_York',
        checkInTime: '15:30',
        checkOutTime: '10:30',
      }),
    );
    expect(fixture.componentInstance.successMessage()).toContain('Harbor Hotel');
  });
});
