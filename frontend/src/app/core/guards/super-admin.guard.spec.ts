import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { ActivatedRouteSnapshot, Router, RouterStateSnapshot, UrlTree } from '@angular/router';
import { Observable, firstValueFrom, isObservable, of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../auth/auth.service';
import { superAdminGuard } from './super-admin.guard';

describe('superAdminGuard', () => {
  const loginUrl = {} as UrlTree;
  const auth = {
    me: vi.fn(),
  };
  const router = {
    createUrlTree: vi.fn().mockReturnValue(loginUrl),
  };

  beforeEach(() => {
    auth.me.mockReset();
    router.createUrlTree.mockClear();
    TestBed.configureTestingModule({
      providers: [
        { provide: AuthService, useValue: auth },
        { provide: Router, useValue: router },
      ],
    });
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  function activate(): Observable<unknown> {
    const result = TestBed.runInInjectionContext(() =>
      superAdminGuard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot),
    );
    return isObservable(result) ? result : of(result);
  }

  it('allows active platform administrators', async () => {
    auth.me.mockReturnValue(of({ isPlatformAdmin: true }));

    await expect(firstValueFrom(activate())).resolves.toBe(true);
    expect(router.createUrlTree).not.toHaveBeenCalled();
  });

  it('redirects authenticated non-administrators to login', async () => {
    auth.me.mockReturnValue(of({ isPlatformAdmin: false }));

    const result = await firstValueFrom(activate());

    expect(result).toBe(loginUrl);
    expect(router.createUrlTree).toHaveBeenCalledWith(['/login']);
  });

  it('redirects unauthenticated users to login', async () => {
    auth.me.mockReturnValue(
      throwError(() => new HttpErrorResponse({ status: 401, statusText: 'Unauthorized' })),
    );

    const result = await firstValueFrom(activate());

    expect(result).toBe(loginUrl);
  });
});
