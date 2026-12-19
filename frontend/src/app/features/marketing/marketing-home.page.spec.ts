import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { WebsiteBuilderService } from '../../core/tenant/website-builder.service';
import { MarketingHomePage } from './marketing-home.page';

describe('MarketingHomePage', () => {
  const websites = {
    getPublicCompanyDirectory: vi.fn(),
  };

  beforeEach(async () => {
    websites.getPublicCompanyDirectory.mockReset();
    websites.getPublicCompanyDirectory.mockReturnValue(
      of([
        {
          tenantSlug: 'harbor-house',
          companyName: 'Harbor House Hotels',
          heroTitle: 'A quiet stay by the water',
          heroSubtitle: 'Independent coastal stays.',
          brandPrimaryColor: null,
          brandAccentColor: null,
        },
      ]),
    );
    await TestBed.configureTestingModule({
      imports: [MarketingHomePage],
      providers: [{ provide: WebsiteBuilderService, useValue: websites }, provideRouter([])],
    }).compileComponents();
  });

  it('presents the platform and links users to the existing login flow', () => {
    const fixture = TestBed.createComponent(MarketingHomePage);
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('h1').textContent).toContain(
      'Make every property easier to run.',
    );
    expect(fixture.nativeElement.querySelectorAll('a[routerLink="/login"]').length).toBe(4);
    expect(fixture.nativeElement.querySelector('#capabilities')).not.toBeNull();
  });

  it('lists only published public company listings and links to their public sites', () => {
    const fixture = TestBed.createComponent(MarketingHomePage);
    fixture.detectChanges();

    expect(websites.getPublicCompanyDirectory).toHaveBeenCalledOnce();
    expect(fixture.nativeElement.textContent).toContain('Harbor House Hotels');
    expect(fixture.nativeElement.textContent).toContain('A quiet stay by the water');
    expect(fixture.nativeElement.querySelector('.listing-link').getAttribute('href')).toBe(
      '/harbor-house',
    );
  });

  it('shows a retryable error instead of hiding directory failures', () => {
    websites.getPublicCompanyDirectory.mockReturnValueOnce(
      throwError(() => new Error('Public API unavailable')),
    );
    const fixture = TestBed.createComponent(MarketingHomePage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'The hotel directory could not be loaded. Please try again.',
    );
    expect(fixture.nativeElement.querySelector('button').textContent).toContain('Try again');
  });
});
