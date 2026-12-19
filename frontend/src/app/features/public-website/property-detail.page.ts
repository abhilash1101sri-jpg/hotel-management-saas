import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, combineLatest, EMPTY, map, switchMap, tap } from 'rxjs';

import {
  PublicProperty,
  PublicWebsite,
  WebsiteBuilderService,
} from '../../core/tenant/website-builder.service';
import { PublicAvailabilitySearchComponent } from './availability-search.component';

@Component({
  selector: 'app-public-property-detail-page',
  standalone: true,
  imports: [PublicAvailabilitySearchComponent, RouterLink],
  templateUrl: './property-detail.page.html',
  styleUrl: './property-detail.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PublicPropertyDetailPage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly websites = inject(WebsiteBuilderService);

  readonly tenantSlug = signal('');
  readonly website = signal<PublicWebsite | null>(null);
  readonly property = signal<PublicProperty | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    combineLatest([this.route.paramMap, this.route.parent!.paramMap])
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.errorMessage.set(null);
          this.property.set(null);
        }),
        switchMap(([params, tenantParams]) => {
          const tenantSlug = tenantParams.get('tenantSlug') ?? '';
          const propertyId = params.get('propertyId') ?? '';
          this.tenantSlug.set(tenantSlug);
          if (!tenantSlug || !propertyId) {
            this.errorMessage.set('This property could not be found.');
            this.loading.set(false);
            return EMPTY;
          }
          return this.websites.getPublicWebsite(tenantSlug).pipe(
            map((website) => ({ website, propertyId })),
            catchError(() => {
              this.errorMessage.set('Property details could not be loaded. Please try again.');
              this.loading.set(false);
              return EMPTY;
            }),
          );
        }),
      )
      .subscribe(({ website, propertyId }) => {
        this.website.set(website);
        const property = website.properties.find((item) => item.id === propertyId) ?? null;
        this.property.set(property);
        if (!property) {
          this.errorMessage.set('This property is not available on the public website.');
        }
        this.loading.set(false);
      });
  }

  propertyAddress(property: PublicProperty): string {
    return [property.address, property.city, property.region, property.countryCode]
      .filter((part): part is string => Boolean(part))
      .join(', ');
  }
}
