import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { ResetPasswordPage } from './reset-password.page';

describe('ResetPasswordPage', () => {
  const authService = {
    resetPassword: vi.fn().mockReturnValue(of({ message: 'Password updated.' })),
  };
  const router = { navigate: vi.fn().mockResolvedValue(true) };
  const activatedRoute = {
    snapshot: { queryParamMap: { get: vi.fn().mockReturnValue('reset-token') } },
  };

  beforeEach(async () => {
    authService.resetPassword.mockClear();
    router.navigate.mockClear();
    activatedRoute.snapshot.queryParamMap.get.mockReturnValue('reset-token');
    await TestBed.configureTestingModule({
      imports: [ResetPasswordPage],
      providers: [
        { provide: AuthService, useValue: authService },
        { provide: Router, useValue: router },
        { provide: ActivatedRoute, useValue: activatedRoute },
      ],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('requires a valid matching password confirmation before submitting', () => {
    const fixture = TestBed.createComponent(ResetPasswordPage);
    const page = fixture.componentInstance;
    page.passwordForm.setValue({
      newPassword: 'new-secure-password',
      confirmPassword: 'different-password',
    });

    page.resetPassword();
    expect(authService.resetPassword).not.toHaveBeenCalled();

    page.passwordForm.controls.confirmPassword.setValue('new-secure-password');
    page.resetPassword();

    expect(authService.resetPassword).toHaveBeenCalledWith('reset-token', 'new-secure-password');
    expect(page.complete()).toBe(true);
  });

  it('does not submit without a token from the email link', () => {
    activatedRoute.snapshot.queryParamMap.get.mockReturnValue(null);
    const fixture = TestBed.createComponent(ResetPasswordPage);
    const page = fixture.componentInstance;
    page.passwordForm.setValue({
      newPassword: 'new-secure-password',
      confirmPassword: 'new-secure-password',
    });

    page.resetPassword();

    expect(authService.resetPassword).not.toHaveBeenCalled();
  });
});
