import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { map, of } from 'rxjs';

import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-login-page',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './login.page.html',
  styleUrl: './login.page.scss',
  host: {
    '[class.tenant-login]': 'tenantSlug() !== null',
  },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LoginPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  private readonly tenantRoute = [...this.route.pathFromRoot]
    .reverse()
    .find((route) => route.snapshot.paramMap.has('tenantSlug'));
  readonly tenantSlug = toSignal(
    this.tenantRoute?.paramMap.pipe(map((params) => params.get('tenantSlug'))) ?? of(null),
    { initialValue: this.tenantRoute?.snapshot.paramMap.get('tenantSlug') ?? null },
  );

  readonly credentialsForm = new FormGroup({
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
    password: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
  readonly busy = signal(false);
  readonly selectingTenant = signal(false);
  readonly isPlatformAdmin = signal(false);
  readonly errorMessage = signal<string | null>(null);

  signIn(): void {
    if (this.credentialsForm.invalid || this.busy()) {
      this.credentialsForm.markAllAsTouched();
      return;
    }

    this.busy.set(true);
    this.errorMessage.set(null);
    this.auth.login(this.credentialsForm.getRawValue()).subscribe({
      next: (result) => {
        this.isPlatformAdmin.set(result.isPlatformAdmin);
        if (result.mustChangePassword) {
          this.busy.set(false);
          void this.router.navigate(['/change-password']);
          return;
        }
        if (result.memberships.length === 0) {
          if (result.isPlatformAdmin) {
            this.selectingTenant.set(true);
            this.busy.set(false);
            return;
          }
          this.busy.set(false);
          this.errorMessage.set('Your account has no active company memberships.');
          return;
        }
        const tenantSlug = this.tenantSlug();
        if (tenantSlug !== null) {
          const membership = result.memberships.find((item) => item.tenantSlug === tenantSlug);
          if (!membership) {
            this.busy.set(false);
            this.errorMessage.set('This account does not have access to this company workspace.');
            return;
          }
          this.openTenant(membership.tenantId);
          return;
        }
        this.busy.set(false);
        void this.router
          .navigate(['/workspaces'])
          .catch(() => this.errorMessage.set('Your company workspaces could not be opened.'));
      },
      error: (error: unknown) => this.handleError(error),
    });
  }

  openPlatformWorkspace(): void {
    if (this.busy() || !this.isPlatformAdmin()) {
      return;
    }
    void this.router.navigate(['/super-admin']);
  }

  private openTenant(tenantId: string): void {
    this.auth.selectTenant(tenantId).subscribe({
      next: () => {
        void this.router.navigate(['/company']).catch(() => {
          this.busy.set(false);
          this.errorMessage.set('The company workspace could not be opened.');
        });
      },
      error: (error: unknown) => this.handleError(error),
    });
  }

  private handleError(error: unknown): void {
    this.busy.set(false);
    const message =
      typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
        ? error.message
        : 'Sign-in failed. Please try again.';
    this.errorMessage.set(message);
  }
}
