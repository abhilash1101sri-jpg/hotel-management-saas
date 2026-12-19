import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  CompanyAdministrationService,
  Property,
  Room,
  RoomType,
} from '../../core/tenant/company-administration.service';

@Component({
  selector: 'app-company-inventory-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './inventory.page.html',
  styleUrl: './inventory.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class InventoryPage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);

  readonly roomTypeForm = new FormGroup({
    code: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(100)],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(250)],
    }),
    baseOccupancy: new FormControl(1, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(100)],
    }),
    maxOccupancy: new FormControl(2, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(100)],
    }),
    description: new FormControl('', { nonNullable: true }),
    status: new FormControl<'active' | 'disabled'>('active', { nonNullable: true }),
  });
  readonly roomForm = new FormGroup({
    roomNumber: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(50)],
    }),
    roomTypeId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    floorLabel: new FormControl('', { nonNullable: true }),
    operationalStatus: new FormControl<Room['operationalStatus']>('active', { nonNullable: true }),
  });
  readonly properties = signal<Property[]>([]);
  readonly selectedPropertyId = signal('');
  readonly roomTypes = signal<RoomType[]>([]);
  readonly rooms = signal<Room[]>([]);
  readonly editingRoomTypeId = signal<string | null>(null);
  readonly editingRoomId = signal<string | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.administration.listProperties().subscribe({
      next: (properties) => {
        this.properties.set(properties);
        if (properties.length) {
          this.selectedPropertyId.set(properties[0].id);
          this.loadInventory();
        } else {
          this.loading.set(false);
        }
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  selectedPropertyName(): string {
    return this.properties().find((item) => item.id === this.selectedPropertyId())?.name ?? '';
  }

  selectProperty(event: Event): void {
    const target = event.target;
    if (target instanceof HTMLSelectElement) {
      this.selectedPropertyId.set(target.value);
      this.resetRoomType();
      this.resetRoom();
      this.loadInventory();
    }
  }

  saveRoomType(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId || this.roomTypeForm.invalid || this.saving()) {
      this.roomTypeForm.markAllAsTouched();
      return;
    }
    const value = this.roomTypeForm.getRawValue();
    const payload = { ...value, description: value.description || null };
    const roomTypeId = this.editingRoomTypeId();
    this.mutate(
      roomTypeId
        ? this.administration.updateRoomType(propertyId, roomTypeId, payload)
        : this.administration.createRoomType(propertyId, payload),
      (roomType) => `Room type ${roomType.name} saved.`,
      () => {
        this.resetRoomType();
        this.loadInventory();
      },
    );
  }

  saveRoom(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId || this.roomForm.invalid || this.saving()) {
      this.roomForm.markAllAsTouched();
      return;
    }
    const value = this.roomForm.getRawValue();
    const payload = { ...value, floorLabel: value.floorLabel || null };
    const roomId = this.editingRoomId();
    this.mutate(
      roomId
        ? this.administration.updateRoom(propertyId, roomId, payload)
        : this.administration.createRoom(propertyId, payload),
      (room) => `Room ${room.roomNumber} saved.`,
      () => {
        this.resetRoom();
        this.loadInventory();
      },
    );
  }

  editRoomType(roomType: RoomType): void {
    this.editingRoomTypeId.set(roomType.id);
    this.roomTypeForm.patchValue({
      code: roomType.code,
      name: roomType.name,
      baseOccupancy: roomType.baseOccupancy,
      maxOccupancy: roomType.maxOccupancy,
      description: roomType.description ?? '',
      status: roomType.status,
    });
  }

  editRoom(room: Room): void {
    this.editingRoomId.set(room.id);
    this.roomForm.patchValue({
      roomNumber: room.roomNumber,
      roomTypeId: room.roomTypeId,
      floorLabel: room.floorLabel ?? '',
      operationalStatus: room.operationalStatus,
    });
  }

  resetRoomType(): void {
    this.editingRoomTypeId.set(null);
    this.roomTypeForm.reset({
      code: '',
      name: '',
      baseOccupancy: 1,
      maxOccupancy: 2,
      description: '',
      status: 'active',
    });
  }

  resetRoom(): void {
    this.editingRoomId.set(null);
    this.roomForm.reset({
      roomNumber: '',
      roomTypeId: '',
      floorLabel: '',
      operationalStatus: 'active',
    });
  }

  typeName(roomTypeId: string): string {
    return this.roomTypes().find((type) => type.id === roomTypeId)?.name ?? 'Unknown type';
  }

  private loadInventory(): void {
    const propertyId = this.selectedPropertyId();
    if (!propertyId) {
      return;
    }
    this.loading.set(true);
    this.administration.listRoomTypes(propertyId).subscribe({
      next: (roomTypes) => {
        this.roomTypes.set(roomTypes);
        this.administration.listRooms(propertyId).subscribe({
          next: (rooms) => {
            this.rooms.set(rooms);
            this.loading.set(false);
          },
          error: (error: unknown) => {
            this.errorMessage.set(this.messageFrom(error));
            this.loading.set(false);
          },
        });
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private mutate<T>(
    request: import('rxjs').Observable<T>,
    successText: (result: T) => string,
    afterSuccess: () => void,
  ): void {
    this.saving.set(true);
    this.errorMessage.set(null);
    request.subscribe({
      next: (result) => {
        this.successMessage.set(successText(result));
        this.saving.set(false);
        afterSuccess();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The inventory request failed.';
  }
}
