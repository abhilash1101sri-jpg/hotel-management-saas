import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { CompanyAdministrationService } from '../../core/tenant/company-administration.service';
import { FrontDeskService } from '../../core/tenant/front-desk.service';
import { FrontDeskPage } from './front-desk.page';

describe('FrontDeskPage permissions', () => {
  const administration = {
    listProperties: vi.fn().mockReturnValue(of([])),
  };
  const frontDesk = {
    capabilities: vi.fn().mockReturnValue(of({ permissions: ['housekeeping.read'] })),
    arrivals: vi.fn().mockReturnValue(of({ items: [] })),
    rooms: vi.fn().mockReturnValue(of([])),
    housekeepingTasks: vi.fn().mockReturnValue(of([])),
    housekeepingStaff: vi.fn().mockReturnValue(of([])),
    maintenanceWorkOrders: vi.fn().mockReturnValue(of([])),
    maintenanceStaff: vi.fn().mockReturnValue(of([])),
    createMaintenanceWorkOrder: vi.fn().mockReturnValue(of({})),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    frontDesk.capabilities.mockReturnValue(of({ permissions: ['housekeeping.read'] }));
    frontDesk.createMaintenanceWorkOrder.mockReturnValue(of({}));
    await TestBed.configureTestingModule({
      imports: [FrontDeskPage],
      providers: [
        { provide: CompanyAdministrationService, useValue: administration },
        { provide: FrontDeskService, useValue: frontDesk },
      ],
    }).compileComponents();
  });

  it('shows only the areas granted to the user and hides management controls', () => {
    const fixture = TestBed.createComponent(FrontDeskPage);
    fixture.detectChanges();

    const pageText = fixture.nativeElement.textContent as string;
    const tabLabels = Array.from(
      fixture.nativeElement.querySelectorAll('nav button'),
      (button: Element) => button.textContent?.trim(),
    );

    expect(tabLabels).toEqual(['Housekeeping']);
    expect(pageText).toContain('Housekeeping queue');
    expect(pageText).not.toContain('Arrivals & folios');
    expect(pageText).not.toContain('Maintenance');
    expect(pageText).not.toContain('Create a cleaning task');
    expect(frontDesk.housekeepingTasks).not.toHaveBeenCalled();
  });

  it('loads the area when the current user has its manage permission', () => {
    frontDesk.capabilities.mockReturnValue(of({ permissions: ['maintenance.manage'] }));
    const fixture = TestBed.createComponent(FrontDeskPage);
    fixture.detectChanges();

    expect(fixture.componentInstance.hasPermission('maintenance.manage')).toBe(true);
    expect(fixture.componentInstance.hasPermission('maintenance.read')).toBe(false);
    expect(fixture.nativeElement.textContent).toContain('Maintenance');
    expect(fixture.nativeElement.textContent).toContain('Report a room issue');
    expect(administration.listProperties).toHaveBeenCalledOnce();
  });

  it('shows the backend message when maintenance creation fails', () => {
    const detail = 'Maintenance cannot take a room out of service during an active stay.';
    frontDesk.capabilities.mockReturnValue(of({ permissions: ['maintenance.manage'] }));
    frontDesk.createMaintenanceWorkOrder.mockReturnValue(
      throwError(() => ({ status: 409, message: detail })),
    );
    const fixture = TestBed.createComponent(FrontDeskPage);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.propertyId.set('property-id');
    component.maintenanceForm.setValue({
      roomId: 'room-id',
      title: 'Electricity failure',
      description: 'Fan is not working',
      priority: 'normal',
    });
    component.createMaintenanceWorkOrder();
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(detail);
    expect(fixture.nativeElement.textContent).not.toContain('The request could not be completed.');
  });
});
