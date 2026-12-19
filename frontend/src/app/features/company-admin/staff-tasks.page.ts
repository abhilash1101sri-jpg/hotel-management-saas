import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';

import { FrontDeskService, FrontDeskTask } from '../../core/tenant/front-desk.service';

interface StatusOption {
  value: 'in_progress' | 'on_hold' | 'completed';
  label: string;
}

@Component({
  selector: 'app-staff-tasks-page',
  standalone: true,
  templateUrl: './staff-tasks.page.html',
  styleUrl: './staff-tasks.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StaffTasksPage implements OnInit {
  private readonly api = inject(FrontDeskService);

  readonly tasks = signal<FrontDeskTask[]>([]);
  readonly comments = signal<Record<string, string>>({});
  readonly statusDrafts = signal<Record<string, StatusOption['value']>>({});
  readonly loading = signal(true);
  readonly savingTask = signal<string | null>(null);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  tasksInProgress(): number {
    return this.tasks().filter((task) => task.status === 'in_progress').length;
  }

  highPriorityTasks(): number {
    return this.tasks().filter((task) => task.priority === 'high').length;
  }

  ngOnInit(): void {
    this.loadTasks();
  }

  taskKey(task: FrontDeskTask): string {
    return `${task.taskType}:${task.id}`;
  }

  availableStatuses(task: FrontDeskTask): StatusOption[] {
    if (task.status === 'assigned') {
      return [{ value: 'in_progress', label: 'Start task' }];
    }
    if (task.taskType === 'housekeeping') {
      return [{ value: 'completed', label: 'Complete task' }];
    }
    if (task.status === 'on_hold') {
      return [{ value: 'in_progress', label: 'Resume task' }];
    }
    return [
      { value: 'on_hold', label: 'Put on hold' },
      { value: 'completed', label: 'Complete work order' },
    ];
  }

  selectedStatus(task: FrontDeskTask): StatusOption['value'] {
    const key = this.taskKey(task);
    return this.statusDrafts()[key] ?? this.availableStatuses(task)[0].value;
  }

  commentForTask(task: FrontDeskTask): string {
    return this.comments()[this.taskKey(task)] || '';
  }

  canSubmit(task: FrontDeskTask): boolean {
    return this.commentForTask(task).trim().length > 0 && this.savingTask() === null;
  }

  setStatus(task: FrontDeskTask, event: Event): void {
    if (!(event.target instanceof HTMLSelectElement)) {
      return;
    }
    const value = event.target.value;
    const selected = this.availableStatuses(task).find((option) => option.value === value);
    if (selected) {
      this.statusDrafts.update((drafts) => ({ ...drafts, [this.taskKey(task)]: selected.value }));
    }
  }

  setComment(task: FrontDeskTask, event: Event): void {
    if (event.target instanceof HTMLTextAreaElement) {
      const comment = event.target.value;
      this.comments.update((comments) => ({
        ...comments,
        [this.taskKey(task)]: comment,
      }));
    }
  }

  submitUpdate(task: FrontDeskTask): void {
    const key = this.taskKey(task);
    const comment = this.comments()[key]?.trim();
    const status = this.selectedStatus(task);
    if (!comment || this.savingTask()) {
      return;
    }

    this.savingTask.set(key);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    if (task.taskType === 'housekeeping') {
      if (status === 'on_hold') {
        return;
      }
      this.api
        .updateAssignedHousekeepingTask(task.id, status, comment)
        .subscribe(this.updateObserver(key));
      return;
    }
    this.api
      .updateAssignedMaintenanceTask(task.id, status, comment)
      .subscribe(this.updateObserver(key));
  }

  private updateObserver(key: string) {
    return {
      next: () => {
        this.comments.update((comments) => this.withoutKey(comments, key));
        this.statusDrafts.update((drafts) => this.withoutKey(drafts, key));
        this.successMessage.set('Task updated. Your comment was recorded.');
        this.savingTask.set(null);
        this.loadTasks();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error));
        this.savingTask.set(null);
      },
    };
  }

  private loadTasks(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.api.assignedTasks().subscribe({
      next: (tasks) => {
        this.tasks.set(tasks);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error));
        this.loading.set(false);
      },
    });
  }

  private withoutKey<T>(values: Record<string, T>, key: string): Record<string, T> {
    const remaining = { ...values };
    delete remaining[key];
    return remaining;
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
      return error.message || 'Tasks could not be loaded. Please try again.';
    }
    return 'Tasks could not be loaded. Please try again.';
  }
}
