import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { TenantAdministrationService } from '../../core/tenant/tenant-administration.service';
import { CompanyHomePage } from './company-home.page';

describe('CompanyHomePage', () => {
  const member = {
    membershipId: 'membership-1',
    userId: 'user-1',
    email: 'staff@example.test',
    displayName: 'Hotel Staff',
    status: 'active',
    roleCode: 'tenant_staff',
  };
  const administration = {
    listMembers: vi.fn().mockReturnValue(of([member])),
    addMember: vi.fn().mockReturnValue(of(member)),
    createStaffAccount: vi.fn().mockReturnValue(of(member)),
    assignMemberRole: vi.fn().mockReturnValue(of(member)),
  };

  beforeEach(async () => {
    administration.listMembers.mockClear();
    administration.addMember.mockClear();
    administration.createStaffAccount.mockClear();
    administration.assignMemberRole.mockClear();
    await TestBed.configureTestingModule({
      imports: [CompanyHomePage],
      providers: [{ provide: TenantAdministrationService, useValue: administration }],
    }).compileComponents();
  });

  it('loads team members and renders role and status', () => {
    const fixture = TestBed.createComponent(CompanyHomePage);
    fixture.detectChanges();

    expect(administration.listMembers).toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('Hotel Staff');
    expect(fixture.nativeElement.textContent).toContain('General staff');
    expect(fixture.nativeElement.textContent).toContain('active');
  });

  it('does not present a failed team request as an empty team', () => {
    administration.listMembers.mockReturnValueOnce(
      throwError(() => new Error('Member list unavailable')),
    );
    const fixture = TestBed.createComponent(CompanyHomePage);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Team list unavailable');
    expect(fixture.nativeElement.textContent).not.toContain('Your team list is empty');
    expect(fixture.nativeElement.textContent).toContain('Member list unavailable');
  });

  it('adds an existing account with the selected operational role', () => {
    const fixture = TestBed.createComponent(CompanyHomePage);
    const page = fixture.componentInstance;
    page.memberForm.setValue({
      email: 'staff@example.test',
      roleCode: 'housekeeping_staff',
    });
    administration.addMember.mockReturnValueOnce(of({ ...member, roleCode: 'housekeeping_staff' }));

    page.addMember();

    expect(administration.addMember).toHaveBeenCalledWith(
      'staff@example.test',
      'housekeeping_staff',
    );
    expect(page.members()).toEqual([{ ...member, roleCode: 'housekeeping_staff' }]);
    expect(page.successMessage()).toContain('Housekeeping staff');
  });

  it('creates a new staff account with a temporary password', () => {
    const fixture = TestBed.createComponent(CompanyHomePage);
    const page = fixture.componentInstance;
    page.staffAccountForm.setValue({
      displayName: 'Hotel Staff',
      email: 'staff@example.test',
      temporaryPassword: 'temporary-password-123',
      roleCode: 'tenant_staff',
    });

    page.createStaffAccount();

    expect(administration.createStaffAccount).toHaveBeenCalledWith({
      displayName: 'Hotel Staff',
      email: 'staff@example.test',
      temporaryPassword: 'temporary-password-123',
      roleCode: 'tenant_staff',
    });
    expect(page.members()).toEqual([member]);
    expect(page.successMessage()).toContain('must change the temporary password');
  });

  it('does not submit a temporary password shorter than 12 characters', () => {
    const fixture = TestBed.createComponent(CompanyHomePage);
    const page = fixture.componentInstance;
    page.staffAccountForm.setValue({
      displayName: 'Hotel Staff',
      email: 'staff@example.test',
      temporaryPassword: 'short',
      roleCode: 'tenant_staff',
    });

    page.createStaffAccount();

    expect(administration.createStaffAccount).not.toHaveBeenCalled();
    expect(page.staffAccountForm.controls.temporaryPassword.touched).toBe(true);
  });

  it('updates an existing non-owner member role', () => {
    const updatedMember = { ...member, roleCode: 'maintenance_manager' };
    administration.assignMemberRole.mockReturnValueOnce(of(updatedMember));
    const fixture = TestBed.createComponent(CompanyHomePage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    const select = fixture.nativeElement.querySelector('#role-user-1') as HTMLSelectElement;
    select.value = 'maintenance_manager';
    select.dispatchEvent(new Event('change', { bubbles: true }));

    fixture.detectChanges();

    expect(administration.assignMemberRole).toHaveBeenCalledWith(
      member.userId,
      'maintenance_manager',
    );
    expect(page.members()).toEqual([updatedMember]);
  });
});
