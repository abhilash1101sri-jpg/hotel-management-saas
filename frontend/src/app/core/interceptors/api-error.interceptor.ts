import {
  HttpBackend,
  HttpClient,
  HttpErrorResponse,
  HttpInterceptorFn,
  HttpRequest,
} from '@angular/common/http';
import { catchError, finalize, map, Observable, shareReplay, switchMap, throwError } from 'rxjs';
import { inject } from '@angular/core';
import { ApiError } from '../../shared/models/api-error.model';

let refreshInFlight: Observable<void> | null = null;

export const apiErrorInterceptor: HttpInterceptorFn = (request, next) => {
  const backend = inject(HttpBackend);
  const preparedRequest = addCsrfHeader(request);
  return next(preparedRequest).pipe(
    catchError((error: unknown) => {
      if (!isRefreshableUnauthorized(error, request)) {
        return throwError(() => toApiError(error));
      }

      return refreshSession(backend).pipe(
        switchMap(() => next(addCsrfHeader(request))),
        catchError((refreshError: unknown) => throwError(() => toApiError(refreshError))),
      );
    }),
  );
};

function isRefreshableUnauthorized(error: unknown, request: HttpRequest<unknown>): boolean {
  if (
    !(error instanceof HttpErrorResponse) ||
    error.status !== 401 ||
    typeof window === 'undefined'
  ) {
    return false;
  }
  const url = new URL(request.url, window.location.href);
  return (
    url.origin === getApiOrigin() &&
    ![
      '/api/v1/auth/login',
      '/api/v1/auth/refresh',
      '/api/v1/auth/logout',
      '/api/v1/auth/forgot-password',
      '/api/v1/auth/reset-password',
    ].includes(url.pathname)
  );
}

function refreshSession(backend: HttpBackend): Observable<void> {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  const csrfToken = readCsrfCookie();
  const refreshUrl = new URL('/api/v1/auth/refresh', getApiOrigin()).toString();
  const refreshRequest = new HttpClient(backend)
    .post(
      refreshUrl,
      {},
      {
        withCredentials: true,
        ...(csrfToken ? { headers: { 'X-CSRF-Token': csrfToken } } : {}),
      },
    )
    .pipe(
      map(() => undefined),
      finalize(() => {
        refreshInFlight = null;
      }),
      shareReplay({ bufferSize: 1, refCount: false }),
    );
  refreshInFlight = refreshRequest;
  return refreshRequest;
}

function addCsrfHeader(request: HttpRequest<unknown>): HttpRequest<unknown> {
  if (
    ['GET', 'HEAD', 'OPTIONS'].includes(request.method) ||
    typeof window === 'undefined' ||
    new URL(request.url, window.location.href).origin !== getApiOrigin()
  ) {
    return request;
  }

  const csrfToken = readCsrfCookie();
  return csrfToken ? request.clone({ setHeaders: { 'X-CSRF-Token': csrfToken } }) : request;
}

function getApiOrigin(): string {
  const apiBaseUrl = window.__HOTEL_SAAS_CONFIG__?.apiBaseUrl;
  return apiBaseUrl ? new URL(apiBaseUrl, window.location.href).origin : window.location.origin;
}

function readCsrfCookie(): string | undefined {
  return document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith('hotel_csrf='))
    ?.slice('hotel_csrf='.length);
}

function toApiError(error: unknown): ApiError {
  if (error instanceof HttpErrorResponse) {
    const payload: unknown = error.error;
    const message =
      getMessage(payload) ??
      getDetail(payload) ??
      (error.status === 0
        ? 'Unable to connect to the server. Check your connection and try again.'
        : error.status >= 500
          ? 'The server encountered an unexpected error. Please try again later.'
          : error.statusText || `The request failed (${error.status}).`);
    const code = getCode(payload);

    return {
      status: error.status,
      message: message || 'The request failed.',
      ...(code === undefined ? {} : { code }),
    };
  }

  if (error instanceof Error) {
    return { status: 0, message: error.message };
  }

  return { status: 0, message: 'An unexpected API error occurred.' };
}

function getDetail(payload: unknown): string | undefined {
  if (
    typeof payload === 'object' &&
    payload !== null &&
    'detail' in payload &&
    typeof payload.detail === 'string'
  ) {
    return payload.detail;
  }
  return undefined;
}

function getMessage(payload: unknown): string | undefined {
  if (
    typeof payload === 'object' &&
    payload !== null &&
    'message' in payload &&
    typeof payload.message === 'string'
  ) {
    return payload.message;
  }

  return undefined;
}

function getCode(payload: unknown): string | undefined {
  if (
    typeof payload === 'object' &&
    payload !== null &&
    'code' in payload &&
    typeof payload.code === 'string'
  ) {
    return payload.code;
  }

  return undefined;
}
