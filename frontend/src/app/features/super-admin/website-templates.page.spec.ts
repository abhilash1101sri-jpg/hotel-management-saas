import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import {
  PlatformAdministrationService,
  PlatformWebsiteTemplate,
} from '../../core/tenant/platform-administration.service';
import { WebsiteTemplatesPage } from './website-templates.page';

describe('WebsiteTemplatesPage', () => {
  const template: PlatformWebsiteTemplate = {
    id: 'template-1',
    code: 'modern-hotel',
    version: 1,
    name: 'Modern Hotel',
    templateSchema: { layout: 'modern', sections: ['hero', 'rooms'] },
    isActive: true,
    createdAt: '2026-01-15T00:00:00Z',
  };
  const platformAdministration = {
    listWebsiteTemplates: vi
      .fn()
      .mockReturnValue(of({ items: [template], total: 1, limit: 100, offset: 0 })),
    createWebsiteTemplateVersion: vi.fn().mockReturnValue(of({ ...template, version: 2 })),
    setWebsiteTemplateActive: vi.fn().mockReturnValue(of({ ...template, isActive: false })),
  };

  beforeEach(async () => {
    platformAdministration.listWebsiteTemplates.mockClear();
    platformAdministration.createWebsiteTemplateVersion.mockClear();
    platformAdministration.setWebsiteTemplateActive.mockClear();
    await TestBed.configureTestingModule({
      imports: [WebsiteTemplatesPage],
      providers: [{ provide: PlatformAdministrationService, useValue: platformAdministration }],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('shows premium-facing layout names while keeping the existing layout keys', () => {
    const fixture = TestBed.createComponent(WebsiteTemplatesPage);
    fixture.detectChanges();

    const layoutSelect = fixture.nativeElement.querySelector(
      '#template-layout',
    ) as HTMLSelectElement;
    expect(Array.from(layoutSelect.options).map((option) => option.textContent?.trim())).toEqual([
      'Heritage',
      'Professional',
      'Signature',
    ]);
    expect(Array.from(layoutSelect.options).map((option) => option.value)).toEqual([
      'classic',
      'modern',
      'boutique',
    ]);
    expect(fixture.nativeElement.querySelector('tbody').textContent).toContain('Professional');
    fixture.destroy();
  });

  it('creates a new version using only supported sections', () => {
    const fixture = TestBed.createComponent(WebsiteTemplatesPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.templateForm.setValue({
      code: 'modern-hotel',
      name: 'Modern Hotel',
      layout: 'modern',
      sections: 'hero, rooms, booking',
      reason: 'Approved website template version',
    });

    page.createVersion();

    expect(platformAdministration.createWebsiteTemplateVersion).toHaveBeenCalledWith(
      {
        code: 'modern-hotel',
        name: 'Modern Hotel',
        templateSchema: { layout: 'modern', sections: ['hero', 'rooms', 'booking'] },
      },
      'Approved website template version',
    );
    expect(page.successMessage()).toContain('version 2 was created');
  });

  it('rejects arbitrary template sections before calling the API', () => {
    const fixture = TestBed.createComponent(WebsiteTemplatesPage);
    const page = fixture.componentInstance;
    page.templateForm.setValue({
      code: 'custom-hotel',
      name: 'Custom Hotel',
      layout: 'classic',
      sections: 'hero, arbitrary-script',
      reason: 'Approved website template version',
    });

    page.createVersion();

    expect(platformAdministration.createWebsiteTemplateVersion).not.toHaveBeenCalled();
    expect(page.errorMessage()).toContain('supported website sections');
  });
});
