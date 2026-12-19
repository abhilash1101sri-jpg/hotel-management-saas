import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';

import {
  WebsiteAsset,
  WebsiteBuilderService,
  WebsiteEditor,
} from '../../core/tenant/website-builder.service';
import { WebsiteBuilderPage } from './website-builder.page';

describe('WebsiteBuilderPage', () => {
  const editor: WebsiteEditor = {
    templates: [
      {
        id: 'template-classic',
        code: 'classic-hotel',
        version: 1,
        name: 'Classic Hotel',
        templateSchema: {
          layout: 'classic',
          sections: ['hero', 'about', 'rooms', 'amenities', 'gallery', 'location', 'contact'],
          contentSchema: null,
        },
      },
      {
        id: 'template-boutique',
        code: 'boutique-retreat',
        version: 1,
        name: 'Boutique Retreat',
        templateSchema: {
          layout: 'boutique',
          sections: ['hero', 'rooms', 'contact'],
          contentSchema: null,
        },
      },
      {
        id: 'template-resort',
        code: 'luxury-resort',
        version: 1,
        name: 'Luxury Resort',
        templateSchema: {
          layout: 'resort',
          sections: [
            'hero',
            'about',
            'rooms',
            'amenities',
            'gallery',
            'location',
            'contact',
            'booking',
          ],
          contentSchema: null,
        },
      },
    ],
    website: null,
    companyName: 'Harbor House',
    brandPrimaryColor: '#174B84',
    brandAccentColor: '#E8A23A',
    tenantSlug: 'harbor-house',
    properties: [],
  };
  const websites = {
    getEditor: vi.fn().mockReturnValue(of(editor)),
    getContactSubmissions: vi.fn().mockReturnValue(of([])),
    saveDraft: vi.fn().mockReturnValue(of(editor)),
    publish: vi.fn().mockReturnValue(of({ websiteId: 'website-1', version: {} })),
    rollback: vi.fn().mockReturnValue(of(editor)),
    uploadAsset: vi.fn(),
    getAssetUrl: vi.fn(),
    getPublicWebsite: vi.fn(),
    submitContact: vi.fn(),
    resolveApiUrl: vi.fn(),
  };

  beforeEach(async () => {
    websites.getEditor.mockClear();
    websites.getContactSubmissions.mockClear();
    websites.saveDraft.mockClear();
    websites.uploadAsset.mockClear();
    await TestBed.configureTestingModule({
      imports: [WebsiteBuilderPage],
      providers: [{ provide: WebsiteBuilderService, useValue: websites }],
    }).compileComponents();
  });

  it('lists and selects each active website template', () => {
    const fixture = TestBed.createComponent(WebsiteBuilderPage);
    fixture.detectChanges();

    const select = fixture.nativeElement.querySelector('#website-template') as HTMLSelectElement;
    expect(select.options.length).toBe(3);
    expect(select.options[1].textContent).toContain('Boutique Retreat');

    select.value = 'template-resort';
    select.dispatchEvent(new Event('change'));
    fixture.detectChanges();

    expect(fixture.componentInstance.selectedTemplateId()).toBe('template-resort');
    expect(fixture.nativeElement.textContent).toContain(
      'hero, about, rooms, amenities, gallery, location, contact, booking',
    );
    expect(fixture.nativeElement.querySelector('.website-preview .layout-resort')).not.toBeNull();
    fixture.destroy();
  });

  it('saves the first-template content as a draft', () => {
    const fixture = TestBed.createComponent(WebsiteBuilderPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.form.patchValue({
      heroTitle: 'A quiet stay by the water',
      heroSubtitle: 'Rooms and hospitality in the heart of the harbor.',
      aboutHtml: '<p>Welcome to our hotel.</p>',
      contactEmail: 'stay@example.test',
    });

    page.saveDraft();

    expect(websites.saveDraft).toHaveBeenCalledWith(
      'template-classic',
      expect.objectContaining({
        heroTitle: 'A quiet stay by the water',
        aboutHtml: '<p>Welcome to our hotel.</p>',
        contactEmail: 'stay@example.test',
      }),
    );
    expect(page.successMessage()).toBe('Website draft saved.');
    fixture.destroy();
  });

  it('persists selected property and room photos with website content', () => {
    const fixture = TestBed.createComponent(WebsiteBuilderPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.form.patchValue({ heroTitle: 'A quiet stay by the water' });
    page.propertyImages.set([{ propertyId: 'property-1', assetId: 'asset-1' }]);
    page.roomImages.set([
      {
        propertyId: 'property-1',
        roomTypeId: 'room-1',
        assetId: 'asset-2',
        altText: 'Garden suite',
      },
    ]);

    page.saveDraft();

    expect(websites.saveDraft).toHaveBeenCalledWith(
      'template-classic',
      expect.objectContaining({
        propertyImages: [{ propertyId: 'property-1', assetId: 'asset-1' }],
        roomImages: [
          {
            propertyId: 'property-1',
            roomTypeId: 'room-1',
            assetId: 'asset-2',
            altText: 'Garden suite',
          },
        ],
      }),
    );
    fixture.destroy();
  });

  it('uploads several photos directly to one room type', () => {
    const fixture = TestBed.createComponent(WebsiteBuilderPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.editor.set({
      ...editor,
      website: {
        id: 'website-1',
        templateId: 'template-classic',
        status: 'draft',
        draftVersionId: null,
        publishedVersionId: null,
        draftContent: null,
        assets: [],
        versions: [],
      },
    });

    const files = [
      new File(['image'], 'bedroom.jpg', { type: 'image/jpeg' }),
      new File(['image'], 'sitting-area.jpg', { type: 'image/jpeg' }),
    ];
    websites.uploadAsset.mockImplementation((_kind: string, file: File) => {
      const asset: WebsiteAsset = {
        id: file.name,
        kind: 'gallery',
        mediaType: file.type,
        originalFilename: file.name,
        byteLength: file.size,
        url: `/media/${file.name}`,
      };
      return of(asset);
    });
    const input = document.createElement('input');
    Object.defineProperty(input, 'files', { value: files });
    const event = new Event('change');
    Object.defineProperty(event, 'target', { value: input });

    page.uploadRoomImages('property-1', 'room-1', event);

    expect(websites.uploadAsset).toHaveBeenCalledTimes(2);
    expect(websites.uploadAsset).toHaveBeenNthCalledWith(1, 'gallery', files[0]);
    expect(websites.uploadAsset).toHaveBeenNthCalledWith(2, 'gallery', files[1]);
    expect(page.roomImages()).toEqual([
      {
        propertyId: 'property-1',
        roomTypeId: 'room-1',
        assetId: 'bedroom.jpg',
        altText: 'bedroom',
      },
      {
        propertyId: 'property-1',
        roomTypeId: 'room-1',
        assetId: 'sitting-area.jpg',
        altText: 'sitting area',
      },
    ]);
    expect(page.successMessage()).toBe('2 room photos uploaded.');
    fixture.destroy();
  });

  it('uploads multiple gallery images from a single selection', () => {
    const fixture = TestBed.createComponent(WebsiteBuilderPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.editor.set({
      ...editor,
      website: {
        id: 'website-1',
        templateId: 'template-classic',
        status: 'draft',
        draftVersionId: null,
        publishedVersionId: null,
        draftContent: null,
        assets: [],
        versions: [],
      },
    });

    const files = [
      new File(['image'], 'lobby.jpg', { type: 'image/jpeg' }),
      new File(['image'], 'pool.jpg', { type: 'image/jpeg' }),
    ];
    websites.uploadAsset.mockImplementation((_kind: string, file: File) => {
      const asset: WebsiteAsset = {
        id: file.name,
        kind: 'gallery',
        mediaType: file.type,
        originalFilename: file.name,
        byteLength: file.size,
        url: `/media/${file.name}`,
      };
      return of(asset);
    });
    const input = document.createElement('input');
    Object.defineProperty(input, 'files', { value: files });
    const event = new Event('change');
    Object.defineProperty(event, 'target', { value: input });

    page.uploadGalleryImages(event);

    expect(websites.uploadAsset).toHaveBeenCalledTimes(2);
    expect(page.gallery()).toEqual([
      { assetId: 'lobby.jpg', altText: 'lobby' },
      { assetId: 'pool.jpg', altText: 'pool' },
    ]);
    expect(page.successMessage()).toBe('2 gallery images uploaded.');
    fixture.destroy();
  });
});
