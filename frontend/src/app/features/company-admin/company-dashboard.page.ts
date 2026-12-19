import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Observable, catchError, forkJoin, map, of, switchMap } from 'rxjs';

import { AuthService } from '../../core/auth/auth.service';
import { TenantMembership } from '../../core/auth/auth.models';
import {
  CompanyAdministrationService,
  Property,
  PropertyRoomTypeDashboard,
  PropertyRoomTypeRevenue,
  RoomTypeDashboardItem,
  RoomType,
} from '../../core/tenant/company-administration.service';

interface PropertyOverview {
  property: Property;
  roomTypes: RoomType[];
  metrics: RoomTypeDashboardItem[];
  revenue: PropertyRoomTypeRevenue | null;
  inventoryError: string | null;
  revenueError: string | null;
}

interface PropertyMetrics {
  totalRooms: number;
  availableRooms: number;
  occupiedRooms: number;
  reservedRooms: number;
  outOfServiceRooms: number;
  maintenanceRooms: number;
  dirtyRooms: number;
  cleaningRooms: number;
}

@Component({
  selector: 'app-company-dashboard-page',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './company-dashboard.page.html',
  styleUrl: './company-dashboard.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompanyDashboardPage implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly administration = inject(CompanyAdministrationService);

  readonly company = signal<TenantMembership | null>(null);
  readonly properties = signal<PropertyOverview[]>([]);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);

  totalRooms(): number | null {
    return this.totalMetric('totalRooms');
  }

  totalAvailableRooms(): number | null {
    return this.totalMetric('availableRooms');
  }

  totalOccupiedRooms(): number | null {
    return this.totalMetric('occupiedRooms');
  }

  portfolioOccupancy(): string | null {
    const properties = this.properties();
    if (properties.some((property) => property.inventoryError)) {
      return null;
    }

    const totals = properties.reduce(
      (summary, property) => {
        const metrics = this.propertyMetrics(property);
        summary.totalRooms += metrics.totalRooms;
        summary.occupiedRooms += metrics.occupiedRooms;
        return summary;
      },
      { totalRooms: 0, occupiedRooms: 0 },
    );
    return this.formatOccupancy(totals.occupiedRooms, totals.totalRooms);
  }

  propertyMetrics(property: PropertyOverview): PropertyMetrics {
    return property.metrics.reduce(
      (summary, item) => {
        summary.totalRooms += item.totalRooms;
        summary.availableRooms += item.availableRooms;
        summary.occupiedRooms += item.occupiedRooms;
        summary.reservedRooms += item.reservedRooms;
        summary.outOfServiceRooms += item.outOfServiceRooms;
        summary.maintenanceRooms += item.maintenanceRooms;
        summary.dirtyRooms += item.dirtyRooms;
        summary.cleaningRooms += item.cleaningRooms;
        return summary;
      },
      {
        totalRooms: 0,
        availableRooms: 0,
        occupiedRooms: 0,
        reservedRooms: 0,
        outOfServiceRooms: 0,
        maintenanceRooms: 0,
        dirtyRooms: 0,
        cleaningRooms: 0,
      },
    );
  }

  propertyOccupancy(property: PropertyOverview): string | null {
    if (property.inventoryError) {
      return null;
    }
    const metrics = this.propertyMetrics(property);
    return this.formatOccupancy(metrics.occupiedRooms, metrics.totalRooms);
  }

  roomCountForProperty(property: PropertyOverview): number {
    return this.propertyMetrics(property).totalRooms;
  }

  ngOnInit(): void {
    this.auth.me().subscribe({
      next: (identity) => {
        if (!identity.selectedTenantId) {
          this.loading.set(false);
          void this.router
            .navigate(['/workspaces'])
            .catch(() => this.errorMessage.set('Choose a company to open your workspace.'));
          return;
        }

        const selectedCompany = identity.memberships.find(
          (membership) => membership.tenantId === identity.selectedTenantId,
        );
        if (!selectedCompany) {
          this.errorMessage.set('The selected company is no longer available to your account.');
          this.loading.set(false);
          return;
        }
        this.company.set(selectedCompany);
        this.loadProperties();
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  roomMetricsForType(
    property: PropertyOverview,
    roomTypeId: string,
  ): RoomTypeDashboardItem | undefined {
    return property.metrics.find((item) => item.roomTypeId === roomTypeId);
  }

  revenueForType(property: PropertyOverview, roomTypeId: string): string {
    if (property.revenue === null) {
      return 'Unavailable';
    }
    const amounts = property.revenue.items.filter((item) => item.roomTypeId === roomTypeId);
    if (amounts.length === 0) {
      return `${property.property.currency} 0.00`;
    }
    return amounts.map((item) => `${item.currency} ${item.amount}`).join(' · ');
  }

  private loadProperties(): void {
    this.administration
      .listProperties()
      .pipe(
        switchMap((properties) =>
          properties.length
            ? forkJoin(properties.map((property) => this.loadPropertyOverview(property)))
            : of<PropertyOverview[]>([]),
        ),
      )
      .subscribe({
        next: (properties) => {
          this.properties.set(properties);
          this.loading.set(false);
        },
        error: (error: unknown) => this.fail(error),
      });
  }

  private loadPropertyOverview(property: Property): Observable<PropertyOverview> {
    return forkJoin({
      roomTypes: this.administration.listRoomTypes(property.id),
      dashboard: this.administration.roomTypeDashboard(property.id),
    }).pipe(
      switchMap(({ roomTypes, dashboard }) =>
        this.administration.roomTypeRevenue(property.id).pipe(
          map((revenue) => this.propertyOverview(property, roomTypes, dashboard, revenue, null)),
          catchError((error: unknown) =>
            of(
              this.propertyOverview(property, roomTypes, dashboard, null, this.messageFrom(error)),
            ),
          ),
        ),
      ),
      catchError((error: unknown) =>
        of({
          property,
          roomTypes: [],
          metrics: [],
          revenue: null,
          inventoryError: this.messageFrom(error),
          revenueError: null,
        }),
      ),
    );
  }

  private propertyOverview(
    property: Property,
    roomTypes: RoomType[],
    dashboard: PropertyRoomTypeDashboard,
    revenue: PropertyRoomTypeRevenue | null,
    revenueError: string | null,
  ): PropertyOverview {
    return {
      property,
      roomTypes,
      metrics: dashboard.items,
      revenue,
      inventoryError: null,
      revenueError,
    };
  }

  private totalMetric(metric: keyof PropertyMetrics): number | null {
    const properties = this.properties();
    if (properties.some((property) => property.inventoryError)) {
      return null;
    }
    return properties.reduce(
      (total, property) => total + this.propertyMetrics(property)[metric],
      0,
    );
  }

  private formatOccupancy(occupied: number, total: number): string {
    return `${(total ? (occupied / total) * 100 : 0).toFixed(1)}%`;
  }

  private fail(error: unknown): void {
    this.errorMessage.set(this.messageFrom(error));
    this.loading.set(false);
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The company overview could not be loaded.';
  }
}
