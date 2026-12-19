import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, combineLatest, EMPTY, map, switchMap, tap } from 'rxjs';

import {
  PublicProperty,
  PublicRoomType,
  PublicWebsite,
  WebsiteBuilderService,
} from '../../core/tenant/website-builder.service';
import { PublicAvailabilitySearchComponent } from './availability-search.component';

@Component({
  selector: 'app-public-room-detail-page',
  standalone: true,
  imports: [PublicAvailabilitySearchComponent, RouterLink],
  templateUrl: './room-detail.page.html',
  styleUrl: './room-detail.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PublicRoomDetailPage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly websites = inject(WebsiteBuilderService);

  readonly tenantSlug = signal('');
  readonly website = signal<PublicWebsite | null>(null);
  readonly property = signal<PublicProperty | null>(null);
  readonly roomType = signal<PublicRoomType | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);
  readonly selectedImageIndex = signal(0);
  readonly roomImages = computed(() => {
    const roomType = this.roomType();
    if (!roomType) {
      return [];
    }
    if (roomType.images.length > 0) {
      return roomType.images;
    }
    return roomType.imageUrl
      ? [{ url: roomType.imageUrl, altText: roomType.imageAltText ?? roomType.name }]
      : [];
  });
  readonly selectedRoomImage = computed(
    () => this.roomImages()[this.selectedImageIndex()] ?? this.roomImages()[0] ?? null,
  );

  ngOnInit(): void {
    combineLatest([this.route.paramMap, this.route.parent!.paramMap])
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.errorMessage.set(null);
          this.property.set(null);
          this.roomType.set(null);
          this.selectedImageIndex.set(0);
        }),
        switchMap(([params, tenantParams]) => {
          const tenantSlug = tenantParams.get('tenantSlug') ?? '';
          const propertyId = params.get('propertyId') ?? '';
          const roomTypeId = params.get('roomTypeId') ?? '';
          this.tenantSlug.set(tenantSlug);
          if (!tenantSlug || !propertyId || !roomTypeId) {
            this.errorMessage.set('This room could not be found.');
            this.loading.set(false);
            return EMPTY;
          }
          return this.websites.getPublicWebsite(tenantSlug).pipe(
            map((website) => ({ website, propertyId, roomTypeId })),
            catchError(() => {
              this.errorMessage.set('Room details could not be loaded. Please try again.');
              this.loading.set(false);
              return EMPTY;
            }),
          );
        }),
      )
      .subscribe(({ website, propertyId, roomTypeId }) => {
        const property = website.properties.find((item) => item.id === propertyId) ?? null;
        const roomType = property?.roomTypes.find((item) => item.id === roomTypeId) ?? null;
        this.website.set(website);
        this.property.set(property);
        this.roomType.set(roomType);
        if (!property || !roomType) {
          this.errorMessage.set('This room is not available on the public website.');
        }
        this.loading.set(false);
      });
  }

  propertyAddress(property: PublicProperty): string {
    return [property.address, property.city, property.region, property.countryCode]
      .filter((part): part is string => Boolean(part))
      .join(', ');
  }

  selectRoomImage(index: number): void {
    this.selectedImageIndex.set(index);
  }
}
