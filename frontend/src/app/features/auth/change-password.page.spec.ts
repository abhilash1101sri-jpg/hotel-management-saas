import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { ChangePasswordPage } from './change-password.page';

describe('ChangePasswordPage', () => {
  const authService = {
    changePassword: vi.fn().mockReturnValue(of({ message: 'Password updated.' })),
  };
  const router = { navigate: vi.fn().mockResolvedValue(true) };

  beforeEach(async () => {
    authService.changePassword.mockClear();
    router.navigate.mockClear();
    await TestBed.configureTestingModule({
      imports: [ChangePasswordPage],
      providers: [
        { provide: AuthService, useValue: authService },
        { provide: Router, useValue: router },
      ],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('updates the password only when confirmation matches and signs in again afterward', () => {
    const fixture = TestBed.createComponent(ChangePasswordPage);
    const page = fixture.componentInstance;
    fixture.detectChanges();
    page.passwordForm.setValue({
      currentPassword: 'temporary-password',
      newPassword: 'new-secure-password',
      confirmPassword: 'mismatched-password',
    });

    page.updatePassword();
    expect(authService.changePassword).not.toHaveBeenCalled();

    page.passwordForm.controls.confirmPassword.setValue('new-secure-password');
    page.updatePassword();

    expect(authService.changePassword).toHaveBeenCalledWith(
      'temporary-password',
      'new-secure-password',
    );
    expect(page.complete()).toBe(true);
    page.signInAgain();
    expect(router.navigate).toHaveBeenCalledWith(['/login']);
  });
});
