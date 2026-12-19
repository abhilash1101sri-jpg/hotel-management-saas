import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export type BookingStatus =
  | 'HELD'
  | 'PENDING'
  | 'CONFIRMED'
  | 'CHECKED_IN'
  | 'CHECKED_OUT'
  | 'CANCELLED'
  | 'EXPIRED'
  | 'NO_SHOW';

export interface Booking {
  id: string;
  bookingCode: string;
  propertyId: string;
  guestId: string;
  guestName: string;
  guestEmail: string | null;
  status: BookingStatus;
  source: string;
  paymentMethod: 'offline' | null;
  checkIn: string;
  checkOut: string;
  adults: number;
  children: number;
  currency: string;
  roomAmount: string;
  taxAmount: string;
  discountAmount: string;
  totalAmount: string;
  promotionCode: string | null;
  holdExpiresAt: string | null;
  createdAt: string;
}

export interface GuestInput {
  firstName: string;
  lastName: string;
  email: string;
  phone: string;
}

export interface BookingInput {
  propertyId: string;
  roomTypeId: string;
  ratePlanId: string;
  checkIn: string;
  checkOut: string;
  adults: number;
  children: number;
  guest: GuestInput;
  promotionCode: string | null;
  specialRequests: string | null;
  paymentMethod: 'offline' | null;
}

export interface PublicBookingOption {
  propertyId: string;
  propertyName: string;
  currency: string;
  roomTypeId: string;
  roomTypeName: string;
  maxOccupancy: number;
  ratePlanId: string;
  ratePlanName: string;
}

export interface AvailabilityOption {
  ratePlanId: string;
  ratePlanName: string;
  roomTypeId: string;
  roomTypeName: string;
  availableRooms: number;
  currency: string;
  roomAmount: string;
  taxAmount: string;
  discountAmount: string;
  totalAmount: string;
}

export interface BookingHistory {
  sequenceNo: number;
  fromStatus: string | null;
  toStatus: string;
  changedAt: string;
  actorUserId: string | null;
  reason: string | null;
}

export interface BookingPaymentHistory {
  id: string;
  eventType: 'payment' | 'refund';
  amount: string;
  currency: string;
  provider: string;
  providerReference: string | null;
  status: string;
  occurredAt: string;
  reason: string | null;
}

export interface BookingHistoryResponse {
  booking: Booking;
  history: BookingHistory[];
  paymentHistory: BookingPaymentHistory[];
  paidTotal: string;
  outstandingBalance: string;
}

export interface Promotion {
  id: string;
  propertyId: string;
  code: string;
  discountType: 'percentage' | 'fixed';
  discountValue: string;
  status: 'active' | 'disabled';
}

@Injectable({ providedIn: 'root' })
export class BookingService {
  private readonly apiClient = inject(ApiClientService);
  private readonly companyUrl = '/api/v1/company-admin/bookings';
  private readonly publicUrl = '/api/v1/public/bookings';

  publicOptions(tenantSlug: string): Observable<PublicBookingOption[]> {
    return this.apiClient.get<PublicBookingOption[]>(
      `${this.publicUrl}/${encodeURIComponent(tenantSlug)}/properties`,
    );
  }

  searchAvailability(
    tenantSlug: string,
    input: {
      propertyId: string;
      roomTypeId?: string;
      checkIn: string;
      checkOut: string;
      adults: number;
      children: number;
      promotionCode?: string;
    },
  ): Observable<{ propertyId: string; options: AvailabilityOption[] }> {
    return this.apiClient.post<
      typeof input,
      { propertyId: string; checkIn: string; checkOut: string; options: AvailabilityOption[] }
    >(`${this.publicUrl}/${encodeURIComponent(tenantSlug)}/availability`, input);
  }

  searchCompanyAvailability(input: {
    propertyId: string;
    roomTypeId?: string;
    checkIn: string;
    checkOut: string;
    adults: number;
    children: number;
    promotionCode?: string;
  }): Observable<{ propertyId: string; options: AvailabilityOption[] }> {
    return this.apiClient.post<
      typeof input,
      { propertyId: string; checkIn: string; checkOut: string; options: AvailabilityOption[] }
    >(`${this.companyUrl}/availability`, input);
  }

  createPublicHold(
    tenantSlug: string,
    payload: BookingInput,
    idempotencyKey: string,
  ): Observable<{ booking: Booking; confirmationToken: string }> {
    return this.apiClient.post<BookingInput, { booking: Booking; confirmationToken: string }>(
      `${this.publicUrl}/${encodeURIComponent(tenantSlug)}/holds`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  confirmPublicBooking(
    tenantSlug: string,
    bookingId: string,
    confirmationToken: string,
  ): Observable<Booking> {
    return this.apiClient.post<{ confirmationToken: string }, Booking>(
      `${this.publicUrl}/${encodeURIComponent(tenantSlug)}/${encodeURIComponent(bookingId)}/confirm`,
      { confirmationToken },
    );
  }

  listBookings(propertyId: string): Observable<{ items: Booking[] }> {
    return this.apiClient.get<{ items: Booking[] }>(
      `${this.companyUrl}?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  createAdminBooking(
    payload: BookingInput & {
      source: 'admin' | 'walk_in' | 'phone';
      initialStatus: 'pending' | 'confirmed';
    },
    idempotencyKey: string,
  ): Observable<Booking> {
    return this.apiClient.post<typeof payload, Booking>(this.companyUrl, payload, {
      'Idempotency-Key': idempotencyKey,
    });
  }

  changeStatus(
    bookingId: string,
    status: BookingStatus,
    reason: string | null,
  ): Observable<Booking> {
    return this.apiClient.post<{ status: BookingStatus; reason: string | null }, Booking>(
      `${this.companyUrl}/${encodeURIComponent(bookingId)}/status`,
      { status, reason },
    );
  }

  getHistory(bookingId: string): Observable<BookingHistoryResponse> {
    return this.apiClient.get<BookingHistoryResponse>(
      `${this.companyUrl}/${encodeURIComponent(bookingId)}/history`,
    );
  }

  listGuests(propertyId: string): Observable<
    Array<{
      id: string;
      firstName: string;
      lastName: string;
      email: string | null;
      phone: string | null;
    }>
  > {
    return this.apiClient.get<
      Array<{
        id: string;
        firstName: string;
        lastName: string;
        email: string | null;
        phone: string | null;
      }>
    >(`${this.companyUrl}/guests?property_id=${encodeURIComponent(propertyId)}`);
  }

  createGuest(propertyId: string, guest: GuestInput) {
    return this.apiClient.post<
      GuestInput,
      {
        id: string;
        firstName: string;
        lastName: string;
        email: string | null;
        phone: string | null;
      }
    >(`${this.companyUrl}/properties/${encodeURIComponent(propertyId)}/guests`, guest);
  }

  listPromotions(propertyId: string): Observable<Promotion[]> {
    return this.apiClient.get<Promotion[]>(
      `${this.companyUrl}/properties/${encodeURIComponent(propertyId)}/promotions`,
    );
  }

  createPromotion(
    propertyId: string,
    payload: Pick<Promotion, 'code' | 'discountType' | 'discountValue'>,
  ): Observable<Promotion> {
    return this.apiClient.post<typeof payload & { propertyId: string }, Promotion>(
      `${this.companyUrl}/properties/${encodeURIComponent(propertyId)}/promotions`,
      { ...payload, propertyId },
    );
  }

  updatePromotion(propertyId: string, promotionId: string, status: Promotion['status']) {
    return this.apiClient.patch<{ status: Promotion['status'] }, Promotion>(
      `${this.companyUrl}/properties/${encodeURIComponent(propertyId)}/promotions/${encodeURIComponent(promotionId)}`,
      { status },
    );
  }

  updateTaxRate(propertyId: string, taxRate: string): Observable<{ taxRate: string }> {
    return this.apiClient.put<{ taxRate: string }, { taxRate: string }>(
      `${this.companyUrl}/properties/${encodeURIComponent(propertyId)}/tax-rate`,
      {
        taxRate,
      },
    );
  }

  recordOfflinePayment(
    bookingId: string,
    amount: string,
    reference: string,
    idempotencyKey: string,
  ): Observable<{
    id: string;
    bookingId: string;
    amount: string;
    currency: string;
    provider: string;
    status: string;
    paidAt: string | null;
  }> {
    return this.apiClient.post<
      { amount: string; reference: string | null },
      {
        id: string;
        bookingId: string;
        amount: string;
        currency: string;
        provider: string;
        status: string;
        paidAt: string | null;
      }
    >(
      `${this.companyUrl}/${encodeURIComponent(bookingId)}/offline-payments`,
      { amount, reference: reference || null },
      { 'Idempotency-Key': idempotencyKey },
    );
  }
}
