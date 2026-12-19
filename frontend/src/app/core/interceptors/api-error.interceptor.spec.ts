import {
  HttpClient,
  HttpErrorResponse,
  provideHttpClient,
  withInterceptors,
} from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { apiErrorInterceptor } from './api-error.interceptor';

describe('apiErrorInterceptor', () => {
  let httpTestingController: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    httpTestingController = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpTestingController.verify();
    document.cookie = 'hotel_csrf=; Max-Age=0';
  });

  it('normalizes HTTP errors and preserves server message and code', () => {
    let responseError: unknown;

    TestBed.inject(HttpClient)
      .get('/api/properties')
      .subscribe({
        error: (error: unknown) => {
          responseError = error;
        },
      });

    httpTestingController
      .expectOne('/api/properties')
      .flush(
        { message: 'Property access denied', code: 'FORBIDDEN' },
        { status: 403, statusText: 'Forbidden' },
      );

    expect(responseError).toEqual({
      status: 403,
      message: 'Property access denied',
      code: 'FORBIDDEN',
    });
    expect(responseError).not.toBeInstanceOf(HttpErrorResponse);
  });

  it('uses a user-safe message for an internal server error without a response message', () => {
    let responseError: unknown;

    TestBed.inject(HttpClient)
      .get('/api/properties')
      .subscribe({
        error: (error: unknown) => {
          responseError = error;
        },
      });

    httpTestingController
      .expectOne('/api/properties')
      .flush(null, { status: 500, statusText: 'Internal Server Error' });

    expect(responseError).toEqual({
      status: 500,
      message: 'The server encountered an unexpected error. Please try again later.',
    });
  });

  it('sends the readable CSRF cookie in a header for same-origin mutations', () => {
    document.cookie = 'hotel_csrf=csrf-test-token';

    TestBed.inject(HttpClient).post('/api/properties', {}).subscribe();

    const request = httpTestingController.expectOne('/api/properties');
    expect(request.request.headers.get('X-CSRF-Token')).toBe('csrf-test-token');
    request.flush({});
  });

  it('refreshes an expired session once and retries the original request', () => {
    document.cookie = 'hotel_csrf=old-csrf-token';
    let response: { name: string } | undefined;

    TestBed.inject(HttpClient)
      .post<{ name: string }>('/api/properties', {})
      .subscribe((value) => {
        response = value;
      });

    httpTestingController
      .expectOne('/api/properties')
      .flush({ detail: 'Expired' }, { status: 401, statusText: 'Unauthorized' });

    const refresh = httpTestingController.expectOne('http://localhost:3000/api/v1/auth/refresh');
    expect(refresh.request.withCredentials).toBe(true);
    expect(refresh.request.headers.get('X-CSRF-Token')).toBe('old-csrf-token');
    document.cookie = 'hotel_csrf=new-csrf-token';
    refresh.flush({ message: 'Session refreshed.' });

    const retry = httpTestingController.expectOne('/api/properties');
    expect(retry.request.headers.get('X-CSRF-Token')).toBe('new-csrf-token');
    retry.flush({ name: 'Harbor Hotel' });
    expect(response).toEqual({ name: 'Harbor Hotel' });
  });
});
