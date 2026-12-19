import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  CompanyAdministrationService,
  Property,
} from '../../core/tenant/company-administration.service';
import {
  FrontDeskArrival,
  FrontDeskCapabilities,
  FrontDeskService,
  GuestCharge,
  HousekeepingTask,
  MaintenanceWorkOrder,
  OperationalRoom,
  RoomAssignmentOption,
  StaffOption,
} from '../../core/tenant/front-desk.service';

type FrontDeskTab = 'arrivals' | 'housekeeping' | 'maintenance';
type FrontDeskPermission = FrontDeskCapabilities['permissions'][number];

@Component({
  selector: 'app-front-desk-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './front-desk.page.html',
  styleUrl: './front-desk.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FrontDeskPage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);
  private readonly api = inject(FrontDeskService);

  readonly properties = signal<Property[]>([]);
  readonly propertyId = signal('');
  readonly activeTab = signal<FrontDeskTab>('arrivals');
  readonly permissions = signal<FrontDeskCapabilities['permissions']>([]);
  readonly arrivals = signal<FrontDeskArrival[]>([]);
  readonly rooms = signal<OperationalRoom[]>([]);
  readonly roomOptions = signal<Record<string, RoomAssignmentOption[]>>({});
  readonly housekeepingTasks = signal<HousekeepingTask[]>([]);
  readonly maintenanceOrders = signal<MaintenanceWorkOrder[]>([]);
  readonly housekeepingStaff = signal<StaffOption[]>([]);
  readonly maintenanceStaff = signal<StaffOption[]>([]);
  readonly charges = signal<GuestCharge[]>([]);
  readonly chargeBooking = signal<FrontDeskArrival | null>(null);
  readonly guestDetails = signal<FrontDeskArrival | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly housekeepingError = signal<string | null>(null);
  readonly maintenanceError = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);
  private pendingChargeKey: string | null = null;

  readonly chargeForm = new FormGroup({
    chargeCode: new FormControl('service', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    quantity: new FormControl('1', { nonNullable: true, validators: [Validators.required] }),
    unitAmount: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
  readonly housekeepingForm = new FormGroup({
    roomId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    priority: new FormControl<'normal' | 'high' | 'urgent'>('normal', { nonNullable: true }),
    instructions: new FormControl('', { nonNullable: true }),
  });
  readonly maintenanceForm = new FormGroup({
    roomId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    title: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    priority: new FormControl<'low' | 'normal' | 'high' | 'urgent'>('normal', {
      nonNullable: true,
    }),
  });

  ngOnInit(): void {
    this.api.capabilities().subscribe({
      next: ({ permissions }) => {
        this.permissions.set(permissions);
        const firstTab = this.firstAvailableTab();
        if (!firstTab) {
          this.loading.set(false);
          return;
        }
        this.activeTab.set(firstTab);
        this.administration.listProperties().subscribe({
          next: (properties) => {
            this.properties.set(properties);
            const selected =
              properties.find((property) => property.status === 'active') ?? properties[0];
            if (selected) {
              this.propertyId.set(selected.id);
              this.loadPropertyData();
            } else {
              this.loading.set(false);
            }
          },
          error: (error: unknown) => {
            this.errorMessage.set(this.describeError(error));
            this.loading.set(false);
          },
        });
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error));
        this.loading.set(false);
      },
    });
  }

  hasPermission(permission: FrontDeskPermission): boolean {
    return this.permissions().includes(permission);
  }

  hasAnyPermission(...permissions: FrontDeskPermission[]): boolean {
    return permissions.some((permission) => this.hasPermission(permission));
  }

  private firstAvailableTab(): FrontDeskTab | null {
    if (this.hasAnyPermission('frontdesk.read', 'frontdesk.manage')) {
      return 'arrivals';
    }
    if (this.hasAnyPermission('housekeeping.read', 'housekeeping.manage')) {
      return 'housekeeping';
    }
    if (this.hasAnyPermission('maintenance.read', 'maintenance.manage')) {
      return 'maintenance';
    }
    return null;
  }

  toggleGuestDetails(arrival: FrontDeskArrival): void {
    this.guestDetails.update((current) =>
      current?.bookingId === arrival.bookingId ? null : arrival,
    );
  }

  selectProperty(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.propertyId.set(event.target.value);
      this.errorMessage.set(null);
      this.housekeepingError.set(null);
      this.maintenanceError.set(null);
      this.guestDetails.set(null);
      this.chargeBooking.set(null);
      this.loadPropertyData();
    }
  }

  loadPropertyData(): void {
    const propertyId = this.propertyId();
    if (!propertyId) {
      return;
    }
    this.loading.set(true);
    const canReadFrontDesk = this.hasAnyPermission('frontdesk.read', 'frontdesk.manage');
    this.loading.set(canReadFrontDesk);
    if (canReadFrontDesk) {
      this.api.arrivals(propertyId).subscribe({
        next: (result) => {
          this.arrivals.set(result.items);
          this.loading.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.describeError(error));
          this.loading.set(false);
        },
      });
    }
    if (
      this.hasAnyPermission(
        'frontdesk.read',
        'frontdesk.manage',
        'housekeeping.read',
        'housekeeping.manage',
        'maintenance.read',
        'maintenance.manage',
      )
    ) {
      this.api.rooms(propertyId).subscribe({
        next: (rooms) => this.rooms.set(rooms),
        error: (error: unknown) => this.errorMessage.set(this.describeError(error)),
      });
    }
    if (this.hasAnyPermission('housekeeping.read', 'housekeeping.manage')) {
      this.api.housekeepingTasks(propertyId).subscribe({
        next: (tasks) => {
          this.housekeepingTasks.set(tasks);
          this.housekeepingError.set(null);
        },
        error: (error: unknown) => this.housekeepingError.set(this.describeError(error)),
      });
      if (this.hasPermission('housekeeping.manage')) {
        this.api.housekeepingStaff().subscribe({
          next: (staff) => this.housekeepingStaff.set(staff),
          error: (error: unknown) => this.housekeepingError.set(this.describeError(error)),
        });
      }
    }
    if (this.hasAnyPermission('maintenance.read', 'maintenance.manage')) {
      this.api.maintenanceWorkOrders(propertyId).subscribe({
        next: (orders) => {
          this.maintenanceOrders.set(orders);
          this.maintenanceError.set(null);
        },
        error: (error: unknown) => this.maintenanceError.set(this.describeError(error)),
      });
      if (this.hasPermission('maintenance.manage')) {
        this.api.maintenanceStaff().subscribe({
          next: (staff) => this.maintenanceStaff.set(staff),
          error: (error: unknown) => this.maintenanceError.set(this.describeError(error)),
        });
      }
    }
  }

  loadRoomOptions(arrival: FrontDeskArrival): void {
    this.api.roomAssignmentOptions(arrival.bookingId).subscribe({
      next: (options) =>
        this.roomOptions.update((current) => ({ ...current, [arrival.bookingId]: options })),
      error: (error: unknown) => this.errorMessage.set(this.describeError(error)),
    });
  }

  assignRoom(arrival: FrontDeskArrival, roomId: string): void {
    if (!roomId || this.saving()) {
      return;
    }
    this.mutate(
      this.api.assignRoom(arrival.bookingId, roomId),
      `Room assigned to booking ${arrival.bookingCode}.`,
    );
  }

  checkIn(arrival: FrontDeskArrival): void {
    this.mutate(
      this.api.checkIn(arrival.bookingId, null),
      `Guest checked in for ${arrival.bookingCode}.`,
    );
  }

  checkOut(arrival: FrontDeskArrival): void {
    this.mutate(
      this.api.checkOut(arrival.bookingId, null),
      `Guest checked out. Housekeeping task created for ${arrival.roomNumber}.`,
    );
  }

  openCharges(arrival: FrontDeskArrival): void {
    this.chargeBooking.set(arrival);
    this.charges.set([]);
    this.api.charges(arrival.bookingId).subscribe({
      next: (response) => this.charges.set(response.items),
      error: (error: unknown) => this.errorMessage.set(this.describeError(error)),
    });
  }

  addCharge(): void {
    const booking = this.chargeBooking();
    if (!booking || this.chargeForm.invalid || this.saving()) {
      this.chargeForm.markAllAsTouched();
      return;
    }
    this.pendingChargeKey ??= crypto.randomUUID();
    const value = this.chargeForm.getRawValue();
    this.saving.set(true);
    this.errorMessage.set(null);
    this.api
      .addCharge(
        booking.bookingId,
        {
          chargeCode: value.chargeCode,
          description: value.description,
          quantity: value.quantity,
          unitAmount: value.unitAmount,
        },
        this.pendingChargeKey,
      )
      .subscribe({
        next: (charge) => {
          this.pendingChargeKey = null;
          this.charges.update((current) => [...current, charge]);
          this.chargeForm.reset({
            chargeCode: 'service',
            description: '',
            quantity: '1',
            unitAmount: '',
          });
          this.successMessage.set('Additional charge posted to the guest folio.');
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.describeError(error));
          this.saving.set(false);
        },
      });
  }

  createHousekeepingTask(): void {
    if (this.housekeepingForm.invalid || !this.propertyId() || this.saving()) {
      this.housekeepingForm.markAllAsTouched();
      return;
    }
    const value = this.housekeepingForm.getRawValue();
    this.saving.set(true);
    this.api
      .createHousekeepingTask({
        propertyId: this.propertyId(),
        roomId: value.roomId,
        priority: value.priority,
        instructions: value.instructions.trim() || null,
      })
      .subscribe({
        next: () => {
          this.housekeepingForm.reset({ roomId: '', priority: 'normal', instructions: '' });
          this.housekeepingError.set(null);
          this.successMessage.set('Housekeeping task created; room marked not ready.');
          this.saving.set(false);
          this.refreshHousekeeping();
          this.refreshRooms();
        },
        error: (error: unknown) => {
          this.housekeepingError.set(this.describeError(error));
          this.saving.set(false);
        },
      });
  }

  assignHousekeeping(task: HousekeepingTask, userId: string): void {
    if (!userId || this.saving()) {
      return;
    }
    this.api.assignHousekeepingTask(task.id, userId).subscribe({
      next: () => this.refreshHousekeeping(),
      error: (error: unknown) => this.housekeepingError.set(this.describeError(error)),
    });
  }

  setHousekeepingStatus(task: HousekeepingTask, status: 'in_progress' | 'completed'): void {
    if (this.saving()) {
      return;
    }
    this.saving.set(true);
    this.api.updateHousekeepingStatus(task.id, status, null).subscribe({
      next: () => {
        this.successMessage.set(
          status === 'completed'
            ? `Room ${task.roomNumber} marked ready.`
            : `Cleaning started for room ${task.roomNumber}.`,
        );
        this.saving.set(false);
        this.refreshHousekeeping();
        this.refreshRooms();
      },
      error: (error: unknown) => {
        this.housekeepingError.set(this.describeError(error));
        this.saving.set(false);
      },
    });
  }

  createMaintenanceWorkOrder(): void {
    if (this.maintenanceForm.invalid || !this.propertyId() || this.saving()) {
      this.maintenanceForm.markAllAsTouched();
      return;
    }
    const value = this.maintenanceForm.getRawValue();
    this.saving.set(true);
    this.api
      .createMaintenanceWorkOrder({
        propertyId: this.propertyId(),
        roomId: value.roomId,
        title: value.title,
        description: value.description,
        priority: value.priority,
      })
      .subscribe({
        next: () => {
          this.maintenanceForm.reset({
            roomId: '',
            title: '',
            description: '',
            priority: 'normal',
          });
          this.maintenanceError.set(null);
          this.successMessage.set('Maintenance work order created; room taken out of service.');
          this.saving.set(false);
          this.refreshMaintenance();
          this.refreshRooms();
        },
        error: (error: unknown) => {
          this.maintenanceError.set(this.describeError(error));
          this.saving.set(false);
        },
      });
  }

  assignMaintenance(order: MaintenanceWorkOrder, userId: string): void {
    if (!userId || this.saving()) {
      return;
    }
    this.api.assignMaintenanceWorkOrder(order.id, userId).subscribe({
      next: () => this.refreshMaintenance(),
      error: (error: unknown) => this.maintenanceError.set(this.describeError(error)),
    });
  }

  setMaintenanceStatus(
    order: MaintenanceWorkOrder,
    status: 'in_progress' | 'on_hold' | 'completed' | 'cancelled',
  ): void {
    if (this.saving()) {
      return;
    }
    this.saving.set(true);
    this.api.updateMaintenanceStatus(order.id, status, null).subscribe({
      next: () => {
        this.successMessage.set(`Maintenance work order for ${order.roomNumber} updated.`);
        this.saving.set(false);
        this.refreshMaintenance();
        this.refreshRooms();
      },
      error: (error: unknown) => {
        this.maintenanceError.set(this.describeError(error));
        this.saving.set(false);
      },
    });
  }

  private mutate<T>(request: import('rxjs').Observable<T>, success: string): void {
    this.saving.set(true);
    this.errorMessage.set(null);
    request.subscribe({
      next: () => {
        this.successMessage.set(success);
        this.saving.set(false);
        this.chargeBooking.set(null);
        this.loadPropertyData();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error));
        this.saving.set(false);
      },
    });
  }

  private refreshHousekeeping(): void {
    const propertyId = this.propertyId();
    if (propertyId) {
      this.api.housekeepingTasks(propertyId).subscribe({
        next: (tasks) => this.housekeepingTasks.set(tasks),
        error: (error: unknown) => this.housekeepingError.set(this.describeError(error)),
      });
    }
  }

  private refreshMaintenance(): void {
    const propertyId = this.propertyId();
    if (propertyId) {
      this.api.maintenanceWorkOrders(propertyId).subscribe({
        next: (orders) => this.maintenanceOrders.set(orders),
        error: (error: unknown) => this.maintenanceError.set(this.describeError(error)),
      });
    }
  }

  private refreshRooms(): void {
    const propertyId = this.propertyId();
    if (propertyId) {
      this.api.rooms(propertyId).subscribe({
        next: (rooms) => this.rooms.set(rooms),
        error: (error: unknown) => this.errorMessage.set(this.describeError(error)),
      });
    }
  }

  private describeError(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const body: unknown = error.error;
      if (typeof body === 'object' && body !== null && 'detail' in body) {
        const detail = body.detail;
        if (typeof detail === 'string') {
          return detail;
        }
      }
      return error.message || 'The request could not be completed.';
    }
    if (
      typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
    ) {
      return error.message || 'The request could not be completed.';
    }
    return 'The request could not be completed.';
  }
}
