import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { ForgotPasswordPage } from './forgot-password.page';

describe('ForgotPasswordPage', () => {
  const authService = {
    requestPasswordReset: vi.fn().mockReturnValue(of({ message: 'Instructions sent.' })),
  };
  const router = { navigate: vi.fn().mockResolvedValue(true) };

  beforeEach(async () => {
    authService.requestPasswordReset.mockClear();
    router.navigate.mockClear();
    await TestBed.configureTestingModule({
      imports: [ForgotPasswordPage],
      providers: [
        { provide: AuthService, useValue: authService },
        { provide: Router, useValue: router },
      ],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  it('submits a valid email and shows the generic confirmation', () => {
    const fixture = TestBed.createComponent(ForgotPasswordPage);
    const page = fixture.componentInstance;
    page.emailForm.controls.email.setValue('owner@example.com');

    page.requestReset();

    expect(authService.requestPasswordReset).toHaveBeenCalledWith('owner@example.com');
    expect(page.complete()).toBe(true);
  });

  it('does not request a reset for an invalid email', () => {
    const fixture = TestBed.createComponent(ForgotPasswordPage);
    const page = fixture.componentInstance;
    page.emailForm.controls.email.setValue('invalid-email');

    page.requestReset();

    expect(authService.requestPasswordReset).not.toHaveBeenCalled();
  });
});
