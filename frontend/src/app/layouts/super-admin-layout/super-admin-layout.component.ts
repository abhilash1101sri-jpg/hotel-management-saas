import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import {
  AdminNavigationComponent,
  NavigationItem,
} from '../../shared/components/admin-navigation.component';

@Component({
  selector: 'app-super-admin-layout',
  standalone: true,
  imports: [AdminNavigationComponent, RouterOutlet],
  templateUrl: './super-admin-layout.component.html',
  styleUrl: './super-admin-layout.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SuperAdminLayoutComponent {
  readonly navigationItems: readonly NavigationItem[] = [
    { label: 'Dashboard', route: '/super-admin' },
    { label: 'Companies', route: '/super-admin/companies' },
    { label: 'Subscription plans', route: '/super-admin/subscription-plans' },
    { label: 'Website templates', route: '/super-admin/website-templates' },
    { label: 'Tenant usage', route: '/super-admin/tenant-usage' },
    { label: 'Platform reports', route: '/super-admin/reports' },
    { label: 'Audit logs', route: '/super-admin/audit-logs' },
  ];
}
