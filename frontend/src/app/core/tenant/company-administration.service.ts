import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export interface CompanyProfile {
  id: string;
  legalName: string;
  displayName: string;
  taxIdentifier: string | null;
  billingEmail: string | null;
  logoUrl: string | null;
  brandPrimaryColor: string | null;
  brandAccentColor: string | null;
}

export interface Property {
  id: string;
  slug: string;
  name: string;
  timezone: string;
  currency: string;
  taxRate: string;
  checkInTime: string;
  checkOutTime: string;
  status: 'active' | 'disabled' | 'closed';
  addressLine1: string | null;
  addressLine2: string | null;
  city: string | null;
  region: string | null;
  postalCode: string | null;
  countryCode: string | null;
}

export type PropertyInput = Pick<
  Property,
  'slug' | 'name' | 'timezone' | 'currency' | 'checkInTime' | 'checkOutTime'
> &
  Partial<
    Pick<
      Property,
      'addressLine1' | 'addressLine2' | 'city' | 'region' | 'postalCode' | 'countryCode'
    >
  > & {
    status?: 'active' | 'disabled';
  };

export interface RoomType {
  id: string;
  propertyId: string;
  code: string;
  name: string;
  description: string | null;
  baseOccupancy: number;
  maxOccupancy: number;
  status: 'active' | 'disabled';
}

export interface Room {
  id: string;
  propertyId: string;
  roomTypeId: string;
  roomNumber: string;
  floorLabel: string | null;
  operationalStatus: 'active' | 'out_of_service' | 'maintenance' | 'retired';
}

export interface RoomTypeDashboardItem {
  roomTypeId: string;
  roomTypeName: string;
  totalRooms: number;
  activeRooms: number;
  availableRooms: number;
  occupiedRooms: number;
  reservedRooms: number;
  outOfServiceRooms: number;
  maintenanceRooms: number;
  dirtyRooms: number;
  cleaningRooms: number;
  occupancyPercent: string;
}

export interface PropertyRoomTypeDashboard {
  propertyId: string;
  asOfDate: string;
  items: RoomTypeDashboardItem[];
}

export interface RoomTypeRevenueItem {
  roomTypeId: string;
  currency: string;
  amount: string;
}

export interface PropertyRoomTypeRevenue {
  propertyId: string;
  fromDate: string;
  throughDate: string;
  items: RoomTypeRevenueItem[];
}

export interface Facility {
  id: string;
  code: string;
  name: string;
  description: string | null;
}

export interface PropertyFacility {
  facility: Facility;
  details: Record<string, string>;
}

export interface RatePlan {
  id: string;
  roomTypeId: string;
  code: string;
  name: string;
  currency: string;
  refundable: boolean;
  status: 'active' | 'disabled';
}

export interface RateCalendarEntry {
  id: string;
  roomRatePlanId: string;
  stayDate: string;
  amount: string;
  currency: string;
  minimumStay: number | null;
  isClosed: boolean;
}

@Injectable({ providedIn: 'root' })
export class CompanyAdministrationService {
  private readonly apiClient = inject(ApiClientService);
  private readonly baseUrl = '/api/v1/company-admin';

  getCompanyProfile(): Observable<CompanyProfile> {
    return this.apiClient.get<CompanyProfile>(`${this.baseUrl}/company`);
  }

  updateCompanyProfile(payload: Partial<Omit<CompanyProfile, 'id'>>): Observable<CompanyProfile> {
    return this.apiClient.patch<typeof payload, CompanyProfile>(`${this.baseUrl}/company`, payload);
  }

  listProperties(): Observable<Property[]> {
    return this.apiClient
      .get<{ items: Property[] }>(`${this.baseUrl}/properties`)
      .pipe(map((response) => response.items));
  }

  createProperty(payload: Omit<PropertyInput, 'status'>): Observable<Property> {
    return this.apiClient.post<typeof payload, Property>(`${this.baseUrl}/properties`, payload);
  }

  updateProperty(propertyId: string, payload: Partial<PropertyInput>): Observable<Property> {
    return this.apiClient.patch<typeof payload, Property>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}`,
      payload,
    );
  }

  listRoomTypes(propertyId: string): Observable<RoomType[]> {
    return this.apiClient.get<RoomType[]>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/room-types`,
    );
  }

  createRoomType(propertyId: string, payload: Omit<RoomType, 'id' | 'propertyId' | 'status'>) {
    return this.apiClient.post<typeof payload, RoomType>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/room-types`,
      payload,
    );
  }

  updateRoomType(propertyId: string, roomTypeId: string, payload: Partial<RoomType>) {
    return this.apiClient.patch<Partial<RoomType>, RoomType>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/room-types/${encodeURIComponent(roomTypeId)}`,
      payload,
    );
  }

  listRooms(propertyId: string): Observable<Room[]> {
    return this.apiClient.get<Room[]>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/rooms`,
    );
  }

  roomTypeDashboard(propertyId: string): Observable<PropertyRoomTypeDashboard> {
    return this.apiClient.get<PropertyRoomTypeDashboard>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/room-type-dashboard`,
    );
  }

  roomTypeRevenue(propertyId: string): Observable<PropertyRoomTypeRevenue> {
    return this.apiClient.get<PropertyRoomTypeRevenue>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/room-type-revenue`,
    );
  }

  createRoom(
    propertyId: string,
    payload: Pick<Room, 'roomTypeId' | 'roomNumber' | 'floorLabel' | 'operationalStatus'>,
  ): Observable<Room> {
    return this.apiClient.post<typeof payload, Room>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/rooms`,
      payload,
    );
  }

  updateRoom(propertyId: string, roomId: string, payload: Partial<Room>) {
    return this.apiClient.patch<Partial<Room>, Room>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/rooms/${encodeURIComponent(roomId)}`,
      payload,
    );
  }

  listFacilities(): Observable<Facility[]> {
    return this.apiClient
      .get<{ items: Facility[] }>(`${this.baseUrl}/facilities`)
      .pipe(map((response) => response.items));
  }

  createFacility(payload: Pick<Facility, 'code' | 'name' | 'description'>) {
    return this.apiClient.post<typeof payload, Facility>(`${this.baseUrl}/facilities`, payload);
  }

  updateFacility(facilityId: string, payload: Partial<Pick<Facility, 'name' | 'description'>>) {
    return this.apiClient.patch<typeof payload, Facility>(
      `${this.baseUrl}/facilities/${encodeURIComponent(facilityId)}`,
      payload,
    );
  }

  listPropertyFacilities(propertyId: string): Observable<PropertyFacility[]> {
    return this.apiClient.get<PropertyFacility[]>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/facilities`,
    );
  }

  assignFacility(propertyId: string, facilityId: string, details: Record<string, string>) {
    return this.apiClient.put<Record<string, Record<string, string>>, void>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/facilities/${encodeURIComponent(facilityId)}`,
      { details },
    );
  }

  unassignFacility(propertyId: string, facilityId: string) {
    return this.apiClient.delete<void>(
      `${this.baseUrl}/properties/${encodeURIComponent(propertyId)}/facilities/${encodeURIComponent(facilityId)}`,
    );
  }

  listRatePlans(): Observable<RatePlan[]> {
    return this.apiClient
      .get<{ items: RatePlan[] }>(`${this.baseUrl}/rate-plans`)
      .pipe(map((response) => response.items));
  }

  createRatePlan(payload: Omit<RatePlan, 'id' | 'status'>) {
    return this.apiClient.post<typeof payload, RatePlan>(`${this.baseUrl}/rate-plans`, payload);
  }

  updateRatePlan(
    ratePlanId: string,
    payload: Partial<Pick<RatePlan, 'name' | 'refundable' | 'status'>>,
  ) {
    return this.apiClient.patch<typeof payload, RatePlan>(
      `${this.baseUrl}/rate-plans/${encodeURIComponent(ratePlanId)}`,
      payload,
    );
  }

  listRateCalendar(ratePlanId: string): Observable<RateCalendarEntry[]> {
    return this.apiClient
      .get<{ items: RateCalendarEntry[] }>(
        `${this.baseUrl}/rate-plans/${encodeURIComponent(ratePlanId)}/calendar`,
      )
      .pipe(map((response) => response.items));
  }

  setRateCalendar(
    ratePlanId: string,
    stayDate: string,
    payload: { amount: string; minimumStay: number | null; isClosed: boolean },
  ) {
    return this.apiClient.put<typeof payload, RateCalendarEntry>(
      `${this.baseUrl}/rate-plans/${encodeURIComponent(ratePlanId)}/calendar/${encodeURIComponent(stayDate)}`,
      payload,
    );
  }
}
