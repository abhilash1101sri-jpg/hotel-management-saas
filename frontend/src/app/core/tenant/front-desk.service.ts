import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export interface FrontDeskArrival {
  bookingId: string;
  bookingCode: string;
  status: 'CONFIRMED' | 'CHECKED_IN';
  propertyId: string;
  checkIn: string;
  checkOut: string;
  guestId: string;
  guestName: string;
  guestEmail: string | null;
  guestPhone: string | null;
  guestPreferredLocale: string | null;
  adultCount: number;
  childCount: number;
  specialRequests: string | null;
  roomId: string;
  roomNumber: string;
  roomTypeName: string;
  housekeepingStatus: 'ready' | 'dirty' | 'cleaning';
  operationalStatus: 'active' | 'out_of_service' | 'maintenance' | 'retired';
  totalAmount: string;
  currency: string;
}

export interface OperationalRoom {
  id: string;
  roomNumber: string;
  floorLabel: string | null;
  operationalStatus: 'active' | 'out_of_service' | 'maintenance' | 'retired';
  housekeepingStatus: 'ready' | 'dirty' | 'cleaning';
}

export interface RoomAssignmentOption {
  id: string;
  roomNumber: string;
  floorLabel: string | null;
  roomTypeName: string;
  housekeepingStatus: string;
}

export interface FrontDeskOperation {
  bookingId: string;
  bookingCode: string;
  status: string;
  roomNumbers: string[];
  housekeepingTaskIds: string[];
}

export interface StaffOption {
  userId: string;
  displayName: string;
}

export interface HousekeepingTask {
  id: string;
  propertyId: string;
  roomId: string;
  roomNumber: string;
  bookingId: string | null;
  status: 'open' | 'assigned' | 'in_progress' | 'completed' | 'cancelled';
  priority: 'normal' | 'high' | 'urgent';
  instructions: string | null;
  assignedToUserId: string | null;
  assignedToName: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface MaintenanceWorkOrder {
  id: string;
  propertyId: string;
  roomId: string;
  roomNumber: string;
  title: string;
  description: string;
  status: 'open' | 'assigned' | 'in_progress' | 'on_hold' | 'completed' | 'cancelled';
  priority: 'low' | 'normal' | 'high' | 'urgent';
  assignedToUserId: string | null;
  assignedToName: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface FrontDeskTask {
  taskType: 'housekeeping' | 'maintenance';
  id: string;
  propertyId: string;
  propertyName: string;
  roomNumber: string;
  title: string;
  description: string | null;
  instructions: string | null;
  status: 'assigned' | 'in_progress' | 'on_hold';
  priority: string;
  createdAt: string;
  completedAt: string | null;
}

export interface GuestCharge {
  id: string;
  bookingId: string;
  guestId: string;
  chargeCode: string;
  description: string;
  quantity: string;
  unitAmount: string;
  taxAmount: string;
  totalAmount: string;
  currency: string;
  occurredAt: string;
}

export interface FrontDeskCapabilities {
  permissions: Array<
    | 'frontdesk.read'
    | 'frontdesk.manage'
    | 'housekeeping.read'
    | 'housekeeping.manage'
    | 'housekeeping.task.update'
    | 'maintenance.read'
    | 'maintenance.manage'
    | 'maintenance.task.update'
  >;
}

@Injectable({ providedIn: 'root' })
export class FrontDeskService {
  private readonly apiClient = inject(ApiClientService);
  private readonly baseUrl = '/api/v1/company-admin/front-desk';

  capabilities(): Observable<FrontDeskCapabilities> {
    return this.apiClient.get(`${this.baseUrl}/capabilities`);
  }

  assignedTasks(): Observable<FrontDeskTask[]> {
    return this.apiClient.get(`${this.baseUrl}/staff/tasks`);
  }

  updateAssignedHousekeepingTask(
    taskId: string,
    status: 'in_progress' | 'completed',
    comment: string,
  ): Observable<HousekeepingTask> {
    return this.apiClient.patch<
      { status: 'in_progress' | 'completed'; comment: string },
      HousekeepingTask
    >(`${this.baseUrl}/staff/housekeeping/tasks/${encodeURIComponent(taskId)}/status`, {
      status,
      comment,
    });
  }

  updateAssignedMaintenanceTask(
    orderId: string,
    status: 'in_progress' | 'on_hold' | 'completed',
    comment: string,
  ): Observable<MaintenanceWorkOrder> {
    return this.apiClient.patch<
      { status: 'in_progress' | 'on_hold' | 'completed'; comment: string },
      MaintenanceWorkOrder
    >(`${this.baseUrl}/staff/maintenance/work-orders/${encodeURIComponent(orderId)}/status`, {
      status,
      comment,
    });
  }

  arrivals(
    propertyId: string,
    arrivalDate?: string,
  ): Observable<{
    propertyId: string;
    arrivalDate: string;
    items: FrontDeskArrival[];
  }> {
    const dateQuery = arrivalDate ? `&arrival_date=${encodeURIComponent(arrivalDate)}` : '';
    return this.apiClient.get(
      `${this.baseUrl}/arrivals?property_id=${encodeURIComponent(propertyId)}${dateQuery}`,
    );
  }

  rooms(propertyId: string): Observable<OperationalRoom[]> {
    return this.apiClient.get(
      `${this.baseUrl}/rooms?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  roomAssignmentOptions(bookingId: string): Observable<RoomAssignmentOption[]> {
    return this.apiClient.get(`${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/rooms`);
  }

  assignRoom(bookingId: string, roomId: string): Observable<FrontDeskOperation> {
    return this.apiClient.put<{ roomId: string }, FrontDeskOperation>(
      `${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/room`,
      { roomId },
    );
  }

  checkIn(bookingId: string, notes: string | null): Observable<FrontDeskOperation> {
    return this.apiClient.post<{ notes: string | null }, FrontDeskOperation>(
      `${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/check-in`,
      { notes },
    );
  }

  checkOut(bookingId: string, notes: string | null): Observable<FrontDeskOperation> {
    return this.apiClient.post<{ notes: string | null }, FrontDeskOperation>(
      `${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/check-out`,
      { notes },
    );
  }

  charges(bookingId: string): Observable<{ items: GuestCharge[] }> {
    return this.apiClient.get(`${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/charges`);
  }

  addCharge(
    bookingId: string,
    payload: {
      chargeCode: string;
      description: string;
      quantity: string;
      unitAmount: string;
    },
    idempotencyKey: string,
  ): Observable<GuestCharge> {
    return this.apiClient.post<typeof payload, GuestCharge>(
      `${this.baseUrl}/bookings/${encodeURIComponent(bookingId)}/charges`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  housekeepingStaff(): Observable<StaffOption[]> {
    return this.apiClient.get(`${this.baseUrl}/staff/housekeeping`);
  }

  housekeepingTasks(propertyId: string): Observable<HousekeepingTask[]> {
    return this.apiClient.get(
      `${this.baseUrl}/housekeeping/tasks?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  createHousekeepingTask(payload: {
    propertyId: string;
    roomId: string;
    priority: HousekeepingTask['priority'];
    instructions: string | null;
  }): Observable<HousekeepingTask> {
    return this.apiClient.post<typeof payload, HousekeepingTask>(
      `${this.baseUrl}/housekeeping/tasks`,
      payload,
    );
  }

  assignHousekeepingTask(taskId: string, userId: string): Observable<HousekeepingTask> {
    return this.apiClient.patch<{ userId: string }, HousekeepingTask>(
      `${this.baseUrl}/housekeeping/tasks/${encodeURIComponent(taskId)}/assignment`,
      { userId },
    );
  }

  updateHousekeepingStatus(
    taskId: string,
    status: 'in_progress' | 'completed' | 'cancelled',
    reason: string | null,
  ): Observable<HousekeepingTask> {
    return this.apiClient.patch<
      { status: 'in_progress' | 'completed' | 'cancelled'; reason: string | null },
      HousekeepingTask
    >(`${this.baseUrl}/housekeeping/tasks/${encodeURIComponent(taskId)}/status`, {
      status,
      reason,
    });
  }

  maintenanceStaff(): Observable<StaffOption[]> {
    return this.apiClient.get(`${this.baseUrl}/staff/maintenance`);
  }

  maintenanceWorkOrders(propertyId: string): Observable<MaintenanceWorkOrder[]> {
    return this.apiClient.get(
      `${this.baseUrl}/maintenance?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  createMaintenanceWorkOrder(payload: {
    propertyId: string;
    roomId: string;
    title: string;
    description: string;
    priority: MaintenanceWorkOrder['priority'];
  }): Observable<MaintenanceWorkOrder> {
    return this.apiClient.post<typeof payload, MaintenanceWorkOrder>(
      `${this.baseUrl}/maintenance`,
      payload,
    );
  }

  assignMaintenanceWorkOrder(orderId: string, userId: string): Observable<MaintenanceWorkOrder> {
    return this.apiClient.patch<{ userId: string }, MaintenanceWorkOrder>(
      `${this.baseUrl}/maintenance/${encodeURIComponent(orderId)}/assignment`,
      { userId },
    );
  }

  updateMaintenanceStatus(
    orderId: string,
    status: 'in_progress' | 'on_hold' | 'completed' | 'cancelled',
    reason: string | null,
  ): Observable<MaintenanceWorkOrder> {
    return this.apiClient.patch<
      {
        status: 'in_progress' | 'on_hold' | 'completed' | 'cancelled';
        reason: string | null;
      },
      MaintenanceWorkOrder
    >(`${this.baseUrl}/maintenance/${encodeURIComponent(orderId)}/status`, { status, reason });
  }
}
