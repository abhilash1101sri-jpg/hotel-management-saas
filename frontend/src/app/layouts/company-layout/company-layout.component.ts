import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { Router, RouterOutlet } from '@angular/router';
import {
  AdminNavigationComponent,
  NavigationItem,
} from '../../shared/components/admin-navigation.component';
import { FinanceService } from '../../core/tenant/finance.service';
import { FrontDeskService } from '../../core/tenant/front-desk.service';
import { ReportingService } from '../../core/tenant/reporting.service';

@Component({
  selector: 'app-company-layout',
  standalone: true,
  imports: [AdminNavigationComponent, RouterOutlet],
  templateUrl: './company-layout.component.html',
  styleUrl: './company-layout.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompanyLayoutComponent implements OnInit {
  private readonly router = inject(Router);
  private readonly frontDesk = inject(FrontDeskService);
  private readonly finance = inject(FinanceService);
  private readonly reporting = inject(ReportingService);
  readonly navigationItems = signal<readonly NavigationItem[]>([
    { label: 'Dashboard', route: '/company' },
    { label: 'Switch company', route: '/workspaces' },
    { label: 'Team', route: '/company/team' },
    { label: 'Company profile', route: '/company/profile' },
    { label: 'Public website', route: '/company/website' },
    { label: 'Properties', route: '/company/properties' },
    { label: 'Room inventory', route: '/company/inventory' },
    { label: 'Facilities', route: '/company/facilities' },
    { label: 'Rate plans', route: '/company/rates' },
    { label: 'Bookings', route: '/company/bookings' },
  ]);
  readonly navigationError = signal<string | null>(null);

  navigationTitle(): string {
    const items = this.navigationItems();
    return items.length === 1 && items[0]?.route === '/company/my-tasks'
      ? 'Staff workspace'
      : 'Company Admin';
  }

  ngOnInit(): void {
    this.reporting.capabilities().subscribe({
      next: ({ reportTypes }) => {
        if (reportTypes.length) {
          this.navigationItems.update((items) => [
            ...items,
            { label: 'Reports', route: '/company/reports' },
          ]);
        }
      },
      error: () =>
        this.navigationError.set(
          'Report permissions could not be loaded. Refresh the page to try again.',
        ),
    });
    this.finance.capabilities().subscribe({
      next: ({ permissions }) => {
        if (permissions.length) {
          this.navigationItems.update((items) => [
            ...items,
            { label: 'Financial management', route: '/company/finance' },
          ]);
        }
      },
      error: () =>
        this.navigationError.set(
          'Financial permissions could not be loaded. Refresh the page to try again.',
        ),
    });
    this.frontDesk.capabilities().subscribe({
      next: ({ permissions }) => {
        const hasTaskOnlyAccess =
          permissions.some((permission) =>
            ['housekeeping.task.update', 'maintenance.task.update'].includes(permission),
          ) &&
          !permissions.some((permission) =>
            [
              'frontdesk.read',
              'frontdesk.manage',
              'housekeeping.read',
              'housekeeping.manage',
              'maintenance.read',
              'maintenance.manage',
            ].includes(permission),
          );
        if (hasTaskOnlyAccess) {
          this.navigationItems.set([{ label: 'My assigned tasks', route: '/company/my-tasks' }]);
          if (this.router.url.startsWith('/company') && !this.router.url.endsWith('/my-tasks')) {
            void this.router
              .navigateByUrl('/company/my-tasks')
              .catch(() =>
                this.navigationError.set('Your assigned task page could not be opened.'),
              );
          }
          return;
        }
        if (
          permissions.some((permission) =>
            [
              'frontdesk.read',
              'frontdesk.manage',
              'housekeeping.read',
              'housekeeping.manage',
              'maintenance.read',
              'maintenance.manage',
            ].includes(permission),
          )
        ) {
          this.navigationItems.update((items) => [
            ...items,
            { label: 'Front desk', route: '/company/front-desk' },
          ]);
        }
      },
      error: () =>
        this.navigationError.set(
          'Front-desk permissions could not be loaded. Refresh the page to try again.',
        ),
    });
  }
}
