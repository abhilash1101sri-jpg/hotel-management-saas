import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter, Router } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { LoginPage } from './login.page';

describe('LoginPage', () => {
  const authService = {
    login: vi.fn().mockReturnValue(
      of({
        user: { id: 'user-1', email: 'user@example.com', displayName: 'Hotel User' },
        memberships: [
          {
            tenantId: 'tenant-1',
            tenantSlug: 'harbor',
            companyId: 'company-1',
            companyName: 'Harbor Hotels',
          },
        ],
        selectedTenantId: null,
        isPlatformAdmin: false,
        mustChangePassword: false,
      }),
    ),
    selectTenant: vi.fn().mockReturnValue(of({ message: 'Tenant selected.' })),
  };
  let router: Router;

  beforeEach(async () => {
    authService.login.mockClear();
    authService.selectTenant.mockClear();
    await TestBed.configureTestingModule({
      imports: [LoginPage],
      providers: [{ provide: AuthService, useValue: authService }, provideRouter([])],
    }).compileComponents();
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigate').mockResolvedValue(true);
  });

  it('renders credential inputs and a sign-in action', () => {
    const fixture = TestBed.createComponent(LoginPage);
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('input[type="email"]')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('input[type="password"]')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('button').textContent).toContain('Sign in');
  });

  it('opens the authenticated company workspace picker after login', () => {
    const fixture = TestBed.createComponent(LoginPage);
    fixture.detectChanges();
    const component = fixture.componentInstance;
    component.credentialsForm.setValue({
      email: 'user@example.com',
      password: 'secure-password',
    });

    component.signIn();

    expect(authService.login).toHaveBeenCalledWith({
      email: 'user@example.com',
      password: 'secure-password',
    });
    expect(authService.selectTenant).not.toHaveBeenCalled();
    expect(router.navigate).toHaveBeenCalledWith(['/workspaces']);
  });

  it('lets platform administrators open the platform workspace without a tenant membership', () => {
    authService.login.mockReturnValueOnce(
      of({
        user: { id: 'admin-1', email: 'admin@example.com', displayName: 'Platform Admin' },
        memberships: [],
        selectedTenantId: null,
        isPlatformAdmin: true,
        mustChangePassword: false,
      }),
    );
    const fixture = TestBed.createComponent(LoginPage);
    const page = fixture.componentInstance;
    page.credentialsForm.setValue({ email: 'admin@example.com', password: 'secure-password' });

    page.signIn();
    page.openPlatformWorkspace();

    expect(page.selectingTenant()).toBe(true);
    expect(router.navigate).toHaveBeenCalledWith(['/super-admin']);
  });

  it('requires temporary-password accounts to change their password before continuing', () => {
    authService.login.mockReturnValueOnce(
      of({
        user: { id: 'owner-1', email: 'owner@example.com', displayName: 'Company Owner' },
        memberships: [],
        selectedTenantId: null,
        isPlatformAdmin: false,
        mustChangePassword: true,
      }),
    );
    const fixture = TestBed.createComponent(LoginPage);
    const page = fixture.componentInstance;
    page.credentialsForm.setValue({ email: 'owner@example.com', password: 'temporary-password' });

    page.signIn();

    expect(router.navigate).toHaveBeenCalledWith(['/change-password']);
    expect(authService.selectTenant).not.toHaveBeenCalled();
  });
});

describe('Tenant staff sign in', () => {
  it('selects only the authenticated membership for the tenant website', async () => {
    const tenantParamMap = convertToParamMap({ tenantSlug: 'harbor' });
    const rootParamMap = convertToParamMap({});
    const tenantRoute = {
      paramMap: of(tenantParamMap),
      snapshot: { paramMap: tenantParamMap },
    };
    const route = {
      pathFromRoot: [
        { paramMap: of(rootParamMap), snapshot: { paramMap: rootParamMap } },
        tenantRoute,
        { paramMap: of(convertToParamMap({})), snapshot: { paramMap: convertToParamMap({}) } },
      ],
    };
    const tenantAuthService = {
      login: vi.fn().mockReturnValue(
        of({
          user: { id: 'user-1', email: 'user@example.com', displayName: 'Hotel User' },
          memberships: [
            {
              tenantId: 'tenant-1',
              tenantSlug: 'harbor',
              companyId: 'company-1',
              companyName: 'Harbor Hotels',
            },
          ],
          selectedTenantId: null,
          isPlatformAdmin: false,
          mustChangePassword: false,
        }),
      ),
      selectTenant: vi.fn().mockReturnValue(of({ message: 'Tenant selected.' })),
    };
    await TestBed.configureTestingModule({
      imports: [LoginPage],
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: tenantAuthService },
        { provide: ActivatedRoute, useValue: route },
      ],
    }).compileComponents();
    const router = TestBed.inject(Router);
    vi.spyOn(router, 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(LoginPage);
    const page = fixture.componentInstance;
    page.credentialsForm.setValue({ email: 'user@example.com', password: 'secure-password' });

    page.signIn();

    expect(tenantAuthService.selectTenant).toHaveBeenCalledWith('tenant-1');
    expect(router.navigate).toHaveBeenCalledWith(['/company']);
    expect(router.navigate).not.toHaveBeenCalledWith(['/workspaces']);
  });
});
