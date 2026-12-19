import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { WorkspacesPage } from './workspaces.page';

describe('WorkspacesPage', () => {
  const membership = {
    tenantId: 'tenant-1',
    tenantSlug: 'harbor',
    companyId: 'company-1',
    companyName: 'Harbor Hotels',
  };
  const auth = {
    me: vi.fn().mockReturnValue(
      of({
        user: { id: 'user-1', email: 'user@example.test', displayName: 'Hotel User' },
        memberships: [membership],
        selectedTenantId: null,
        isPlatformAdmin: false,
        mustChangePassword: false,
      }),
    ),
    selectTenant: vi.fn().mockReturnValue(of({ message: 'Tenant selected.' })),
  };
  let router: Router;

  beforeEach(async () => {
    auth.me.mockClear();
    auth.selectTenant.mockClear();
    await TestBed.configureTestingModule({
      imports: [WorkspacesPage],
      providers: [{ provide: AuthService, useValue: auth }, provideRouter([])],
    }).compileComponents();
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigate').mockResolvedValue(true);
  });

  it('lists only the authenticated user’s company memberships', () => {
    const fixture = TestBed.createComponent(WorkspacesPage);
    fixture.detectChanges();

    expect(auth.me).toHaveBeenCalled();
    expect(fixture.nativeElement.textContent).toContain('Harbor Hotels');
    expect(fixture.nativeElement.textContent).toContain('harbor');
  });

  it('uses the server-validated tenant selection before opening its company workspace', () => {
    const fixture = TestBed.createComponent(WorkspacesPage);
    fixture.detectChanges();

    fixture.componentInstance.openWorkspace(membership);

    expect(auth.selectTenant).toHaveBeenCalledWith('tenant-1');
    expect(router.navigate).toHaveBeenCalledWith(['/company']);
  });
});
