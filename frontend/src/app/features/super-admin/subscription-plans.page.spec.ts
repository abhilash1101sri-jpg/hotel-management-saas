import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import {
  PlatformAdministrationService,
  PlatformSubscriptionPlan,
} from '../../core/tenant/platform-administration.service';
import { SubscriptionPlansPage } from './subscription-plans.page';

describe('SubscriptionPlansPage', () => {
  const plan: PlatformSubscriptionPlan = {
    id: 'plan-1',
    code: 'standard',
    version: 1,
    name: 'Standard',
    currency: 'USD',
    price: '49.90',
    billingInterval: 'monthly',
    featureLimits: { properties: 2 },
    isActive: true,
    createdAt: '2026-01-15T00:00:00Z',
  };
  const platformAdministration = {
    listSubscriptionPlans: vi
      .fn()
      .mockReturnValue(of({ items: [plan], total: 1, limit: 100, offset: 0 })),
    createSubscriptionPlanVersion: vi
      .fn()
      .mockReturnValue(of({ ...plan, id: 'plan-2', version: 2, isActive: true })),
    setSubscriptionPlanActive: vi.fn().mockReturnValue(of({ ...plan, isActive: false })),
  };

  beforeEach(async () => {
    platformAdministration.listSubscriptionPlans.mockClear();
    platformAdministration.createSubscriptionPlanVersion.mockClear();
    platformAdministration.setSubscriptionPlanActive.mockClear();
    await TestBed.configureTestingModule({
      imports: [SubscriptionPlansPage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('loads versioned plans and submits decimal price without float conversion', () => {
    const fixture = TestBed.createComponent(SubscriptionPlansPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();

    page.planForm.setValue({
      code: 'premium',
      name: 'Premium',
      currency: 'USD',
      price: '199.95',
      billingInterval: 'annual',
      featureLimits: '{"properties": 5, "customDomain": true}',
      reason: 'Approved annual plan release',
    });
    page.createVersion();

    expect(platformAdministration.listSubscriptionPlans).toHaveBeenCalledWith(0, 100);
    expect(platformAdministration.createSubscriptionPlanVersion).toHaveBeenCalledWith(
      {
        code: 'premium',
        name: 'Premium',
        currency: 'USD',
        price: '199.95',
        billingInterval: 'annual',
        featureLimits: { properties: 5, customDomain: true },
      },
      'Approved annual plan release',
    );
    expect(page.successMessage()).toContain('version 2 was created');
    expect(page.planForm.getRawValue()).toEqual({
      code: '',
      name: '',
      currency: 'USD',
      price: '',
      billingInterval: 'monthly',
      featureLimits: '{"properties": 1, "rooms": 50}',
      reason: '',
    });
  });

  it('rejects invalid feature-limit JSON without sending a request', () => {
    const fixture = TestBed.createComponent(SubscriptionPlansPage);
    const page = fixture.componentInstance;
    page.planForm.setValue({
      code: 'premium',
      name: 'Premium',
      currency: 'USD',
      price: '199.95',
      billingInterval: 'annual',
      featureLimits: '{"properties": -1}',
      reason: 'Approved annual plan release',
    });

    page.createVersion();

    expect(platformAdministration.createSubscriptionPlanVersion).not.toHaveBeenCalled();
    expect(page.errorMessage()).toContain('non-negative numbers or booleans');
  });
});
