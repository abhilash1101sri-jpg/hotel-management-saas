import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { PublicWebsite } from '../../core/tenant/website-builder.service';
import { WebsiteTemplateRendererComponent } from './website-template-renderer.component';

function websiteWithLayout(layout: string): PublicWebsite {
  return {
    companyName: 'Harbor House',
    brandPrimaryColor: null,
    brandAccentColor: null,
    template: {
      id: 'template-1',
      code: 'boutique-retreat',
      version: 1,
      name: 'Boutique Retreat',
      templateSchema: { layout, sections: ['hero', 'rooms', 'contact'] },
    },
    content: {
      heroTitle: 'A quiet stay by the water',
      heroSubtitle: 'A welcoming hotel',
      aboutHtml: '<p>Welcome to our hotel.</p>',
      contactEmail: 'stay@example.test',
      contactPhone: null,
      contactAddress: null,
      logoUrl: null,
      bannerUrl: null,
      gallery: [],
    },
    properties: [],
  };
}

describe('WebsiteTemplateRendererComponent', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [WebsiteTemplateRendererComponent],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('renders a custom template code using its boutique layout', () => {
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', websiteWithLayout('boutique'));
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.hotel-site.layout-boutique')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('h1').textContent).toContain(
      'A quiet stay by the water',
    );
  });

  it('renders modern layouts for custom template codes', () => {
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', websiteWithLayout('modern'));
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.hotel-site.layout-modern')).not.toBeNull();
  });

  it('renders resort facilities and links guests to the company booking flow', () => {
    const website = websiteWithLayout('resort');
    website.brandPrimaryColor = '#0000ff';
    website.brandAccentColor = '#ff0000';
    website.properties = [
      {
        id: 'property-1',
        name: 'Harbor House',
        address: null,
        city: null,
        region: null,
        countryCode: null,
        imageUrl: null,
        imageAltText: null,
        roomTypes: [],
        facilities: [{ name: 'Garden pool', description: 'A heated outdoor pool.' }],
      },
    ];
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', website);
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.hotel-site.layout-resort')).not.toBeNull();
    expect(
      fixture.nativeElement.querySelector('.hotel-site').style.getPropertyValue('--brand-color'),
    ).toBe('#28483c');
    expect(
      fixture.nativeElement.querySelector('.hotel-site').style.getPropertyValue('--accent-color'),
    ).toBe('#c2a16b');
    expect(
      fixture.nativeElement.querySelector('nav a[href="/harbor-house#amenities"]'),
    ).not.toBeNull();
    expect(fixture.nativeElement.querySelector('#amenities').textContent).toContain('Garden pool');
    expect(fixture.nativeElement.querySelector('#amenities').textContent).toContain(
      'A heated outdoor pool.',
    );
    expect(fixture.nativeElement.querySelector('.header-reserve-link').getAttribute('href')).toBe(
      '/harbor-house/book',
    );
    expect(fixture.nativeElement.querySelector('.booking-cta a').getAttribute('href')).toBe(
      '/harbor-house/book',
    );

    fixture.componentRef.setInput('preview', true);
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.header-reserve-link')).toBeNull();
    expect(fixture.nativeElement.querySelector('.booking-cta a').getAttribute('href')).toBe(
      '/harbor-house#stays',
    );
    fixture.destroy();
  });

  it('shows the hotel phone number in the public header but not in preview', () => {
    const website = websiteWithLayout('boutique');
    website.content.contactPhone = '+1-555-0100';
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', website);
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.detectChanges();

    const phoneLink = fixture.nativeElement.querySelector('.header-contact-link');
    expect(phoneLink.getAttribute('href')).toBe('tel:+1-555-0100');
    expect(phoneLink.textContent.trim()).toBe('+1-555-0100');
    expect(fixture.nativeElement.querySelector('.hero-phone')).toBeNull();
    expect(fixture.nativeElement.textContent).not.toContain('Call to reserve');

    fixture.componentRef.setInput('preview', true);
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.header-contact-link')).toBeNull();
    expect(fixture.nativeElement.querySelector('.hero-phone')).toBeNull();
  });

  it('offers staff a link to the tenant sign-in page outside preview mode', () => {
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', websiteWithLayout('boutique'));
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.detectChanges();

    const staffLogin = fixture.nativeElement.querySelector('.staff-login-link');
    expect(staffLogin.getAttribute('href')).toBe('/harbor-house/staff-login');

    fixture.componentRef.setInput('preview', true);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.staff-login-link')).toBeNull();
  });

  it('shows a property photo and one details link without exposing rooms on the homepage', () => {
    const website = websiteWithLayout('boutique');
    website.properties = [
      {
        id: 'property-1',
        name: 'Harbor House',
        address: '1 Shore Road',
        city: 'Harbor City',
        region: null,
        countryCode: 'US',
        imageUrl: '/media/property.jpg',
        imageAltText: 'Harbor House exterior',
        roomTypes: [
          {
            id: 'room-1',
            name: 'Garden Suite',
            description: 'A quiet suite.',
            baseOccupancy: 2,
            maxOccupancy: 4,
            roomCount: 3,
            imageUrl: '/media/room.jpg',
            imageAltText: 'Garden suite',
            images: [],
          },
        ],
        facilities: [{ name: 'Garden', description: 'A shared garden.' }],
      },
    ];
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', website);
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.property-card img').getAttribute('src')).toBe(
      '/media/property.jpg',
    );
    expect(fixture.nativeElement.querySelectorAll('.property-booking').length).toBe(1);
    expect(fixture.nativeElement.querySelector('.property-booking').getAttribute('href')).toBe(
      '/harbor-house/property/property-1',
    );
    expect(fixture.nativeElement.querySelector('.property-card').textContent).not.toContain(
      'Garden Suite',
    );
  });

  it('scrolls navigation links to public sections and keeps the tenant path in their URLs', () => {
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', websiteWithLayout('boutique'));
    fixture.componentRef.setInput('tenantSlug', 'harbor-house');
    fixture.detectChanges();

    const ids = ['about', 'stays', 'gallery', 'contact'];
    const links = Array.from(
      fixture.nativeElement.querySelectorAll('nav a'),
    ) as HTMLAnchorElement[];
    expect(links.map((link) => link.getAttribute('href'))).toEqual(
      ids.map((id) => `/harbor-house#${id}`),
    );
    expect(fixture.nativeElement.querySelector('#gallery')).not.toBeNull();
    expect(fixture.nativeElement.textContent).toContain('Gallery images will be added soon.');

    ids.forEach((id, index) => {
      const section = fixture.nativeElement.querySelector(`#${id}`) as HTMLElement;
      const scrollIntoView = vi.fn();
      section.scrollIntoView = scrollIntoView;
      links[index].click();
      expect(scrollIntoView).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
    });
    fixture.destroy();
  });

  it('does not render a template with an unsupported layout', () => {
    const fixture = TestBed.createComponent(WebsiteTemplateRendererComponent);
    fixture.componentRef.setInput('website', websiteWithLayout('custom'));
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('.unsupported-template')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('.hotel-site')).toBeNull();
  });
});
