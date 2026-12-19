import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiClientService } from './api-client.service';
import { apiErrorInterceptor } from '../interceptors/api-error.interceptor';

interface PropertySummary {
  id: string;
  name: string;
}

describe('ApiClientService', () => {
  let apiClient: ApiClientService;
  let httpTestingController: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([apiErrorInterceptor])),
        provideHttpClientTesting(),
      ],
    });

    apiClient = TestBed.inject(ApiClientService);
    httpTestingController = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpTestingController.verify();
    delete window.__HOTEL_SAAS_CONFIG__;
  });

  it('returns typed responses from HTTP requests', () => {
    let response: PropertySummary | undefined;

    apiClient.get<PropertySummary>('/api/properties/one').subscribe((value) => {
      response = value;
    });

    const request = httpTestingController.expectOne('/api/properties/one');
    expect(request.request.withCredentials).toBe(true);
    request.flush({ id: 'one', name: 'Harbor Hotel' });

    expect(response).toEqual({ id: 'one', name: 'Harbor Hotel' });
  });

  it('uses the runtime API base URL for relative request paths', () => {
    Object.defineProperty(window, '__HOTEL_SAAS_CONFIG__', {
      configurable: true,
      value: { apiBaseUrl: 'https://api.example.com/' },
    });

    apiClient.get<PropertySummary>('/api/properties/one').subscribe();

    httpTestingController.expectOne('https://api.example.com/api/properties/one').flush({
      id: 'one',
      name: 'Harbor Hotel',
    });
  });

  it('does not rewrite absolute request URLs', () => {
    apiClient.get<PropertySummary>('https://api.example.com/api/properties/one').subscribe();

    httpTestingController
      .expectOne('https://api.example.com/api/properties/one')
      .flush({ id: 'one', name: 'Harbor Hotel' });
  });

  it('supports additional security headers on credentialed POST requests', () => {
    apiClient
      .post<Record<string, string>, { message: string }>(
        '/api/v1/super-admin/tenants',
        { tenantSlug: 'harbor' },
        { 'X-Admin-Access-Reason': 'Approved onboarding' },
      )
      .subscribe();

    const request = httpTestingController.expectOne('/api/v1/super-admin/tenants');
    expect(request.request.withCredentials).toBe(true);
    expect(request.request.headers.get('X-Admin-Access-Reason')).toBe('Approved onboarding');
    request.flush({ message: 'created' });
  });

  it('supports additional security headers on credentialed PATCH requests', () => {
    apiClient
      .patch<{ status: string }, { message: string }>(
        '/api/v1/super-admin/companies/tenant-1/status',
        { status: 'suspended' },
        { 'X-Admin-Access-Reason': 'Contract breach investigation' },
      )
      .subscribe();

    const request = httpTestingController.expectOne(
      '/api/v1/super-admin/companies/tenant-1/status',
    );
    expect(request.request.method).toBe('PATCH');
    expect(request.request.withCredentials).toBe(true);
    expect(request.request.headers.get('X-Admin-Access-Reason')).toBe(
      'Contract breach investigation',
    );
    request.flush({ message: 'updated' });
  });

  it('supports credentialed PUT requests for idempotent resource updates', () => {
    apiClient
      .put<{ details: Record<string, string> }, void>(
        '/api/v1/company-admin/properties/property-1/facilities/facility-1',
        { details: {} },
      )
      .subscribe();

    const request = httpTestingController.expectOne(
      '/api/v1/company-admin/properties/property-1/facilities/facility-1',
    );
    expect(request.request.method).toBe('PUT');
    expect(request.request.withCredentials).toBe(true);
    request.flush(null);
  });

  it('supports credentialed DELETE requests', () => {
    apiClient
      .delete<void>('/api/v1/company-admin/properties/property-1/facilities/facility-1')
      .subscribe();

    const request = httpTestingController.expectOne(
      '/api/v1/company-admin/properties/property-1/facilities/facility-1',
    );
    expect(request.request.method).toBe('DELETE');
    expect(request.request.withCredentials).toBe(true);
    request.flush(null);
  });
});
