import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export type CompanyReportType =
  | 'bookings_daily'
  | 'bookings_monthly'
  | 'occupancy'
  | 'arrivals'
  | 'departures'
  | 'revenue'
  | 'guest_balances'
  | 'expenses'
  | 'payments'
  | 'property_comparison';

export interface CompanyReportPage {
  reportType: CompanyReportType;
  items: Array<Record<string, unknown>>;
  total: number;
  limit: number;
  offset: number;
  fromDate: string;
  throughDate: string;
}

export interface ReportJob {
  id: string;
  reportType: CompanyReportType;
  status: 'queued' | 'processing' | 'completed' | 'failed' | 'expired';
  createdAt: string;
  expiresAt: string | null;
  errorMessage: string | null;
}

@Injectable({ providedIn: 'root' })
export class ReportingService {
  private readonly apiClient = inject(ApiClientService);
  private readonly baseUrl = '/api/v1/company-admin/reports';

  capabilities(): Observable<{ reportTypes: CompanyReportType[] }> {
    return this.apiClient.get(`${this.baseUrl}/capabilities`);
  }

  report(
    reportType: CompanyReportType,
    propertyId: string,
    fromDate: string,
    throughDate: string,
    limit: number,
    offset: number,
  ): Observable<CompanyReportPage> {
    const params = new URLSearchParams({
      fromDate,
      throughDate,
      limit: String(limit),
      offset: String(offset),
    });
    if (propertyId) {
      params.set('propertyId', propertyId);
    }
    return this.apiClient.get(`${this.baseUrl}/${reportType}?${params.toString()}`);
  }

  createExport(
    reportType: CompanyReportType,
    propertyId: string,
    fromDate: string,
    throughDate: string,
  ): Observable<ReportJob> {
    return this.apiClient.post(`${this.baseUrl}/${reportType}/exports`, {
      propertyId: propertyId || null,
      fromDate,
      throughDate,
    });
  }

  exportStatus(jobId: string): Observable<ReportJob> {
    return this.apiClient.get(`${this.baseUrl}/exports/${encodeURIComponent(jobId)}`);
  }

  downloadExport(jobId: string): Observable<Blob> {
    return this.apiClient.download(`${this.baseUrl}/exports/${encodeURIComponent(jobId)}/download`);
  }
}
