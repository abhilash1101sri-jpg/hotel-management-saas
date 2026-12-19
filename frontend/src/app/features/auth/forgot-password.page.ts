import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-forgot-password-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './forgot-password.page.html',
  styleUrl: './forgot-password.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ForgotPasswordPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly emailForm = new FormGroup({
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
  });
  readonly busy = signal(false);
  readonly complete = signal(false);
  readonly errorMessage = signal<string | null>(null);

  requestReset(): void {
    if (this.emailForm.invalid || this.busy()) {
      this.emailForm.markAllAsTouched();
      return;
    }

    this.busy.set(true);
    this.errorMessage.set(null);
    this.auth.requestPasswordReset(this.emailForm.controls.email.value).subscribe({
      next: () => {
        this.complete.set(true);
        this.busy.set(false);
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
      : 'The reset request could not be sent. Please try again.';
  }
}
