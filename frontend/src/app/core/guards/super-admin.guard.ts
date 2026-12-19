import { HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, map, of, throwError } from 'rxjs';

import { AuthService } from '../auth/auth.service';

export const superAdminGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.me().pipe(
    map((identity) =>
      identity.mustChangePassword
        ? router.createUrlTree(['/change-password'])
        : identity.isPlatformAdmin
          ? true
          : router.createUrlTree(['/login']),
    ),
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && error.status === 401) {
        return of(router.createUrlTree(['/login']));
      }
      return throwError(() => error);
    }),
  );
};
