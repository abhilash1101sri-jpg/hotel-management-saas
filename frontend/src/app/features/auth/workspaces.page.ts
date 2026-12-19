import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';
import { TenantMembership } from '../../core/auth/auth.models';

@Component({
  selector: 'app-workspaces-page',
  standalone: true,
  templateUrl: './workspaces.page.html',
  styleUrl: './workspaces.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorkspacesPage implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly memberships = signal<TenantMembership[]>([]);
  readonly isPlatformAdmin = signal(false);
  readonly loading = signal(true);
  readonly openingTenantId = signal<string | null>(null);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.auth.me().subscribe({
      next: (identity) => {
        this.memberships.set(identity.memberships);
        this.isPlatformAdmin.set(identity.isPlatformAdmin);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  openWorkspace(membership: TenantMembership): void {
    if (this.openingTenantId()) {
      return;
    }

    this.openingTenantId.set(membership.tenantId);
    this.errorMessage.set(null);
    this.auth.selectTenant(membership.tenantId).subscribe({
      next: () => {
        void this.router.navigate(['/company']).then(
          (navigated) => {
            if (!navigated) {
              this.navigationFailed();
            }
          },
          () => this.navigationFailed(),
        );
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.openingTenantId.set(null);
      },
    });
  }

  openPlatformWorkspace(): void {
    if (!this.isPlatformAdmin() || this.openingTenantId()) {
      return;
    }
    void this.router.navigate(['/super-admin']).catch(() => {
      this.errorMessage.set('The platform workspace could not be opened. Please try again.');
    });
  }

  private navigationFailed(): void {
    this.errorMessage.set('The company workspace could not be opened. Please try again.');
    this.openingTenantId.set(null);
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'Your company workspaces could not be loaded.';
  }
}
