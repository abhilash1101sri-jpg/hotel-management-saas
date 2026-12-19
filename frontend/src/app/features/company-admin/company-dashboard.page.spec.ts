import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import {
  CompanyAdministrationService,
  Property,
  PropertyRoomTypeDashboard,
  PropertyRoomTypeRevenue,
  RoomType,
} from '../../core/tenant/company-administration.service';
import { CompanyDashboardPage } from './company-dashboard.page';

describe('CompanyDashboardPage', () => {
  const membership = {
    tenantId: 'tenant-1',
    tenantSlug: 'harbor',
    companyId: 'company-1',
    companyName: 'Harbor Hotels',
  };
  const property: Property = {
    id: 'property-1',
    slug: 'harbor-house',
    name: 'Harbor House',
    timezone: 'America/New_York',
    currency: 'USD',
    taxRate: '0',
    checkInTime: '15:00:00',
    checkOutTime: '11:00:00',
    status: 'active',
    addressLine1: null,
    addressLine2: null,
    city: 'Harbor City',
    region: 'MA',
    postalCode: null,
    countryCode: 'US',
  };
  const roomType: RoomType = {
    id: 'room-type-1',
    propertyId: property.id,
    code: 'KING',
    name: 'King room',
    description: null,
    baseOccupancy: 2,
    maxOccupancy: 3,
    status: 'active',
  };
  const dashboard: PropertyRoomTypeDashboard = {
    propertyId: property.id,
    asOfDate: '2026-12-13',
    items: [
      {
        roomTypeId: roomType.id,
        roomTypeName: roomType.name,
        totalRooms: 2,
        activeRooms: 1,
        availableRooms: 1,
        occupiedRooms: 0,
        reservedRooms: 0,
        outOfServiceRooms: 1,
        maintenanceRooms: 0,
        dirtyRooms: 0,
        cleaningRooms: 0,
        occupancyPercent: '0.00',
      },
    ],
  };
  const revenue: PropertyRoomTypeRevenue = {
    propertyId: property.id,
    fromDate: '2026-11-14',
    throughDate: '2026-12-13',
    items: [{ roomTypeId: roomType.id, currency: 'USD', amount: '125.50' }],
  };
  const auth = {
    me: vi.fn().mockReturnValue(
      of({
        user: { id: 'user-1', email: 'user@example.test', displayName: 'Hotel User' },
        memberships: [membership],
        selectedTenantId: 'tenant-1',
        isPlatformAdmin: false,
        mustChangePassword: false,
      }),
    ),
  };
  const administration = {
    listProperties: vi.fn().mockReturnValue(of([property])),
    listRoomTypes: vi.fn().mockReturnValue(of([roomType])),
    roomTypeDashboard: vi.fn().mockReturnValue(of(dashboard)),
    roomTypeRevenue: vi.fn().mockReturnValue(of(revenue)),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    auth.me.mockReturnValue(
      of({
        user: { id: 'user-1', email: 'user@example.test', displayName: 'Hotel User' },
        memberships: [membership],
        selectedTenantId: 'tenant-1',
        isPlatformAdmin: false,
        mustChangePassword: false,
      }),
    );
    administration.listProperties.mockReturnValue(of([property]));
    administration.listRoomTypes.mockReturnValue(of([roomType]));
    administration.roomTypeDashboard.mockReturnValue(of(dashboard));
    administration.roomTypeRevenue.mockReturnValue(of(revenue));
    await TestBed.configureTestingModule({
      imports: [CompanyDashboardPage],
      providers: [
        { provide: AuthService, useValue: auth },
        { provide: CompanyAdministrationService, useValue: administration },
        provideRouter([]),
      ],
    }).compileComponents();
  });

  it('shows the signed-in company’s properties and room types with live room counts', () => {
    const fixture = TestBed.createComponent(CompanyDashboardPage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Harbor Hotels');
    expect(fixture.nativeElement.textContent).toContain('Harbor House');
    expect(fixture.nativeElement.textContent).toContain('King room');
    expect(fixture.nativeElement.textContent).toContain('2 rooms');
    expect(fixture.nativeElement.textContent).toContain('1 out of service');
    expect(fixture.nativeElement.textContent).toContain('Available1');
    expect(fixture.nativeElement.textContent).toContain('USD 125.50');
    expect(fixture.nativeElement.textContent).toContain('Portfolio occupancy');
    expect(fixture.nativeElement.textContent).toContain('0.0%');
  });

  it('calculates portfolio occupancy from room totals instead of averaging type percentages', () => {
    administration.roomTypeDashboard.mockReturnValueOnce(
      of({
        ...dashboard,
        items: [
          dashboard.items[0],
          {
            ...dashboard.items[0],
            roomTypeId: 'room-type-2',
            roomTypeName: 'Queen room',
            totalRooms: 8,
            activeRooms: 8,
            availableRooms: 4,
            occupiedRooms: 4,
            outOfServiceRooms: 0,
            occupancyPercent: '50.00',
          },
        ],
      }),
    );
    administration.listRoomTypes.mockReturnValueOnce(of([roomType]));

    const fixture = TestBed.createComponent(CompanyDashboardPage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('40.0%');
  });

  it('shows an explicit inventory error instead of presenting failed inventory as empty', () => {
    administration.roomTypeDashboard.mockReturnValueOnce(
      throwError(() => new Error('Inventory unavailable')),
    );
    const fixture = TestBed.createComponent(CompanyDashboardPage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Inventory unavailable');
    expect(fixture.nativeElement.textContent).not.toContain('King room');
    expect(fixture.nativeElement.textContent).toContain('—');
  });

  it('keeps inventory visible when the user lacks permission to view revenue', () => {
    administration.roomTypeRevenue.mockReturnValueOnce(
      throwError(() => new Error('Finance permission required')),
    );
    const fixture = TestBed.createComponent(CompanyDashboardPage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Available1');
    expect(fixture.nativeElement.textContent).toContain('Room-type revenue is unavailable');
    expect(fixture.nativeElement.textContent).toContain('Finance permission required');
  });

  it('sends users without an active tenant selection back to their company list', () => {
    auth.me.mockReturnValueOnce(
      of({
        user: { id: 'user-1', email: 'user@example.test', displayName: 'Hotel User' },
        memberships: [membership],
        selectedTenantId: null,
        isPlatformAdmin: false,
        mustChangePassword: false,
      }),
    );
    const router = TestBed.inject(Router);
    vi.spyOn(router, 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(CompanyDashboardPage);
    fixture.detectChanges();

    expect(router.navigate).toHaveBeenCalledWith(['/workspaces']);
    expect(administration.listProperties).not.toHaveBeenCalled();
  });
});
