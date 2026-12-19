import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, provideRouter } from '@angular/router';
import { EMPTY } from 'rxjs';

import { BookingService } from '../../core/tenant/booking.service';
import { PublicProperty, WebsiteBuilderService } from '../../core/tenant/website-builder.service';
import { PublicRoomDetailPage } from './room-detail.page';

describe('PublicRoomDetailPage', () => {
  const property: PublicProperty = {
    id: 'property-1',
    name: 'Harbor House',
    address: '1 Shore Road',
    city: 'Harbor City',
    region: null,
    countryCode: 'US',
    imageUrl: null,
    imageAltText: null,
    roomTypes: [
      {
        id: 'room-1',
        name: 'Garden Suite',
        description: 'A private suite with a quiet garden view.',
        baseOccupancy: 2,
        maxOccupancy: 4,
        roomCount: 3,
        imageUrl: '/media/bedroom.jpg',
        imageAltText: 'Bedroom',
        images: [
          { url: '/media/bedroom.jpg', altText: 'Bedroom' },
          { url: '/media/sitting-area.jpg', altText: 'Sitting area' },
          { url: '/media/bathroom.jpg', altText: 'Bathroom' },
        ],
      },
    ],
    facilities: [],
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PublicRoomDetailPage],
      providers: [
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { paramMap: EMPTY, parent: { paramMap: EMPTY } },
        },
        { provide: BookingService, useValue: { searchAvailability: vi.fn() } },
        { provide: WebsiteBuilderService, useValue: { getPublicWebsite: vi.fn() } },
      ],
    }).compileComponents();
  });

  it('displays the assigned room photos and lets guests select one', () => {
    const fixture = TestBed.createComponent(PublicRoomDetailPage);
    const page = fixture.componentInstance;
    page.loading.set(false);
    page.tenantSlug.set('harbor-house');
    page.property.set(property);
    page.roomType.set(property.roomTypes[0]);
    fixture.detectChanges();

    const thumbnails = fixture.nativeElement.querySelectorAll(
      '.room-photo-thumbnail',
    ) as NodeListOf<HTMLButtonElement>;
    expect(thumbnails.length).toBe(3);
    expect((fixture.nativeElement.querySelector('.room-hero-image') as HTMLImageElement).alt).toBe(
      'Bedroom',
    );

    thumbnails[1].click();
    fixture.detectChanges();

    expect((fixture.nativeElement.querySelector('.room-hero-image') as HTMLImageElement).alt).toBe(
      'Sitting area',
    );
    fixture.destroy();
  });
});
