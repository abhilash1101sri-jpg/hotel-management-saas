import { ChangeDetectionStrategy, Component, inject, input, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';

type NavigationIcon =
  | 'building'
  | 'calendar'
  | 'chart'
  | 'clock'
  | 'globe'
  | 'inventory'
  | 'layers'
  | 'people'
  | 'wallet';

export interface NavigationItem {
  label: string;
  route: string;
}

@Component({
  selector: 'app-admin-navigation',
  standalone: true,
  imports: [RouterLink, RouterLinkActive],
  templateUrl: './admin-navigation.component.html',
  styleUrl: './admin-navigation.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AdminNavigationComponent {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly title = input.required<string>();
  readonly items = input.required<readonly NavigationItem[]>();
  readonly loggingOut = signal(false);
  readonly logoutError = signal<string | null>(null);

  iconFor(route: string): NavigationIcon | null {
    if (route.endsWith('/team') || route.endsWith('/my-tasks')) {
      return 'people';
    }
    if (route.includes('property') || route.includes('companies')) {
      return 'building';
    }
    if (route.includes('booking') || route.includes('front-desk')) {
      return 'calendar';
    }
    if (route.includes('inventory') || route.includes('facilities')) {
      return 'inventory';
    }
    if (route.includes('finance') || route.includes('subscription') || route.includes('rates')) {
      return 'wallet';
    }
    if (route.includes('report')) {
      return 'chart';
    }
    if (route.includes('website') || route.includes('template')) {
      return 'globe';
    }
    if (route.includes('audit')) {
      return 'clock';
    }
    if (route.includes('usage')) {
      return 'layers';
    }
    return null;
  }

  logout(): void {
    if (this.loggingOut()) {
      return;
    }

    this.loggingOut.set(true);
    this.logoutError.set(null);
    this.auth.logout().subscribe({
      next: () => {
        this.loggingOut.set(false);
        void this.router.navigateByUrl('/login');
      },
      error: (error: unknown) => {
        this.loggingOut.set(false);
        this.logoutError.set(
          typeof error === 'object' &&
            error !== null &&
            'message' in error &&
            typeof error.message === 'string'
            ? error.message
            : 'Could not sign out. Please try again.',
        );
      },
    });
  }
}
