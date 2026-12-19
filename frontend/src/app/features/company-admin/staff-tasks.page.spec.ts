import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { FrontDeskService, FrontDeskTask } from '../../core/tenant/front-desk.service';
import { StaffTasksPage } from './staff-tasks.page';

describe('StaffTasksPage', () => {
  const task: FrontDeskTask = {
    taskType: 'housekeeping',
    id: 'task-1',
    propertyId: 'property-1',
    propertyName: 'Harbor Hotel',
    roomNumber: '204',
    title: 'Housekeeping',
    description: null,
    instructions: 'Prepare room after checkout.',
    status: 'assigned',
    priority: 'high',
    createdAt: '2026-02-20T12:00:00Z',
    completedAt: null,
  };
  const api = {
    assignedTasks: vi.fn().mockReturnValue(of([task])),
    updateAssignedHousekeepingTask: vi.fn().mockReturnValue(of({})),
    updateAssignedMaintenanceTask: vi.fn().mockReturnValue(of({})),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    api.assignedTasks.mockReturnValue(of([task]));
    await TestBed.configureTestingModule({
      imports: [StaffTasksPage],
      providers: [{ provide: FrontDeskService, useValue: api }],
    }).compileComponents();
  });

  it('shows only tasks returned by the assigned-task API', () => {
    const fixture = TestBed.createComponent(StaffTasksPage);
    fixture.detectChanges();

    expect(api.assignedTasks).toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('Harbor Hotel');
    expect(fixture.nativeElement.textContent).toContain('Room 204');
    expect(fixture.nativeElement.textContent).toContain('Prepare room after checkout.');
    expect(fixture.componentInstance.tasksInProgress()).toBe(0);
    expect(fixture.componentInstance.highPriorityTasks()).toBe(1);
  });

  it('requires and submits a comment with the task status update', () => {
    const fixture = TestBed.createComponent(StaffTasksPage);
    fixture.detectChanges();
    const comment = fixture.nativeElement.querySelector('textarea') as HTMLTextAreaElement;
    comment.value = 'Room cleaned and inspected.';
    comment.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();

    const saveButton = fixture.nativeElement.querySelector('button') as HTMLButtonElement;
    expect(saveButton.disabled).toBe(false);
    saveButton.click();

    expect(api.updateAssignedHousekeepingTask).toHaveBeenCalledWith(
      'task-1',
      'in_progress',
      'Room cleaned and inspected.',
    );
    expect(api.assignedTasks).toHaveBeenCalledTimes(2);
  });
});
