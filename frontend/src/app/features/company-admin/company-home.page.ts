import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  TENANT_ROLE_OPTIONS,
  TenantAdministrationService,
  TenantMember,
  TenantRoleCode,
} from '../../core/tenant/tenant-administration.service';

@Component({
  selector: 'app-company-home-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './company-home.page.html',
  styleUrl: './company-home.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompanyHomePage implements OnInit {
  private readonly administration = inject(TenantAdministrationService);

  readonly memberForm = new FormGroup({
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(320)],
    }),
    roleCode: new FormControl<TenantRoleCode>('tenant_staff', { nonNullable: true }),
  });
  readonly staffAccountForm = new FormGroup({
    displayName: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(200)],
    }),
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(320)],
    }),
    temporaryPassword: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(12), Validators.maxLength(1024)],
    }),
    roleCode: new FormControl<TenantRoleCode>('tenant_staff', { nonNullable: true }),
  });
  readonly roleOptions = TENANT_ROLE_OPTIONS;
  readonly members = signal<TenantMember[]>([]);
  readonly loading = signal(true);
  readonly membersLoadFailed = signal(false);
  readonly addingMember = signal(false);
  readonly creatingStaffAccount = signal(false);
  readonly updatingRoleUserId = signal<string | null>(null);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadMembers();
  }

  addMember(): void {
    if (this.memberForm.invalid || this.addingMember()) {
      this.memberForm.markAllAsTouched();
      return;
    }

    this.addingMember.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.administration
      .addMember(this.memberForm.controls.email.value, this.memberForm.controls.roleCode.value)
      .subscribe({
        next: (member) => {
          this.memberForm.reset();
          this.members.update((currentMembers) => [...currentMembers, member]);
          this.successMessage.set(
            `${member.displayName} was added with the ${this.roleLabel(member.roleCode)} role.`,
          );
          this.addingMember.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.addingMember.set(false);
        },
      });
  }

  createStaffAccount(): void {
    if (this.staffAccountForm.invalid || this.creatingStaffAccount()) {
      this.staffAccountForm.markAllAsTouched();
      return;
    }

    this.creatingStaffAccount.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.administration.createStaffAccount(this.staffAccountForm.getRawValue()).subscribe({
      next: (member) => {
        this.staffAccountForm.reset();
        this.members.update((currentMembers) => [...currentMembers, member]);
        this.successMessage.set(
          `${member.displayName} was added with the ${this.roleLabel(member.roleCode)} role. They must change the temporary password at first sign-in.`,
        );
        this.creatingStaffAccount.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.creatingStaffAccount.set(false);
      },
    });
  }

  updateMemberRole(member: TenantMember, event: Event): void {
    if (!(event.target instanceof HTMLSelectElement)) {
      return;
    }
    const target = event.target;
    const roleOption = this.roleOptions.find((option) => option.code === target.value);
    if (!roleOption) {
      return;
    }
    const roleCode = roleOption.code;
    if (member.roleCode === roleCode || this.updatingRoleUserId()) {
      return;
    }

    this.updatingRoleUserId.set(member.userId);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.administration.assignMemberRole(member.userId, roleCode).subscribe({
      next: (updatedMember) => {
        this.members.update((current) =>
          current.map((item) => (item.userId === updatedMember.userId ? updatedMember : item)),
        );
        this.successMessage.set(
          `${updatedMember.displayName}'s role is now ${this.roleLabel(updatedMember.roleCode)}.`,
        );
        this.updatingRoleUserId.set(null);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.members.update((current) => [...current]);
        this.updatingRoleUserId.set(null);
      },
    });
  }

  roleLabel(roleCode: string | null): string {
    if (roleCode === 'tenant_owner') {
      return 'Tenant owner';
    }
    return this.roleOptions.find((option) => option.code === roleCode)?.label ?? 'No role';
  }

  private loadMembers(): void {
    this.loading.set(true);
    this.membersLoadFailed.set(false);
    this.errorMessage.set(null);
    this.administration.listMembers().subscribe({
      next: (members) => {
        this.members.set(members);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.membersLoadFailed.set(true);
        this.loading.set(false);
      },
    });
  }

  private errorMessageFrom(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const body: unknown = error.error;
      if (typeof body === 'object' && body !== null && 'detail' in body) {
        const detail = body.detail;
        if (typeof detail === 'string') {
          return detail;
        }
      }
      return error.message || 'The member request failed. Please try again.';
    }
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The member request failed. Please try again.';
  }
}
