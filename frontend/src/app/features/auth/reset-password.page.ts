import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-reset-password-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './reset-password.page.html',
  styleUrl: './reset-password.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ResetPasswordPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly token = inject(ActivatedRoute).snapshot.queryParamMap.get('token') ?? '';
  readonly passwordForm = new FormGroup({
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

  resetPassword(): void {
    if (
      !this.token ||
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
    this.auth.resetPassword(this.token, this.passwordForm.controls.newPassword.value).subscribe({
      next: () => {
        this.complete.set(true);
        this.busy.set(false);
        this.passwordForm.reset();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.readErrorMessage(error));
        this.busy.set(false);
      },
    });
  }

  returnToLogin(): void {
    void this.router.navigate(['/login']);
  }

  private readErrorMessage(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The reset link may be invalid or expired. Request a new one and try again.';
  }
}
