import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-change-password-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './change-password.page.html',
  styleUrl: './change-password.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChangePasswordPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly passwordForm = new FormGroup({
    currentPassword: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    newPassword: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(12), Validators.maxLength(1024)],
    }),
    confirmPassword: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });
  readonly busy = signal(false);
  readonly complete = signal(false);
  readonly errorMessage = signal<string | null>(null);

  updatePassword(): void {
    if (
      this.passwordForm.invalid ||
      this.busy() ||
      this.passwordForm.controls.newPassword.value !==
        this.passwordForm.controls.confirmPassword.value
    ) {
      this.passwordForm.markAllAsTouched();
      return;
    }

    this.busy.set(true);
    this.errorMessage.set(null);
    const { currentPassword, newPassword } = this.passwordForm.getRawValue();
    this.auth.changePassword(currentPassword, newPassword).subscribe({
      next: () => {
        this.complete.set(true);
        this.busy.set(false);
        this.passwordForm.reset();
      },
      error: (error: unknown) => {
        this.errorMessage.set(
          typeof error === 'object' &&
            error !== null &&
            'message' in error &&
            typeof error.message === 'string'
            ? error.message
            : 'The password could not be changed. Please try again.',
        );
        this.busy.set(false);
      },
    });
  }

  signInAgain(): void {
    void this.router.navigate(['/login']);
  }
}
