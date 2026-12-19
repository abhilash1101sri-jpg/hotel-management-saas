import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export type PlatformCompanyStatus = 'active' | 'suspended' | 'closed';

export interface PlatformCompany {
  tenantId: string;
  tenantSlug: string;
  tenantStatus: PlatformCompanyStatus;
  companyId: string;
  legalName: string;
  displayName: string;
  companyStatus: 'active' | 'disabled';
  createdAt: string;
}

export interface PlatformCompanyPage {
  items: PlatformCompany[];
  total: number;
  limit: number;
  offset: number;
}

export interface CompanyListFilters {
  offset: number;
  limit: number;
  status?: PlatformCompanyStatus;
  search?: string;
}

export interface PlatformDashboardStats {
  tenantsTotal: number;
  tenantsActive: number;
  tenantsSuspended: number;
  companiesTotal: number;
  companiesActive: number;
  propertiesTotal: number;
  bookingsTotal: number;
  subscriptionsActive: number;
}

export interface PlatformSubscriptionPlan {
  id: string;
  code: string;
  version: number;
  name: string;
  currency: string;
  price: string;
  billingInterval: 'monthly' | 'annual';
  featureLimits: Record<string, number | boolean>;
  isActive: boolean;
  createdAt: string;
}

export interface PlatformSubscriptionPlanPage {
  items: PlatformSubscriptionPlan[];
  total: number;
  limit: number;
  offset: number;
}

export interface PlatformWebsiteTemplate {
  id: string;
  code: string;
  version: number;
  name: string;
  templateSchema: {
    layout: 'classic' | 'modern' | 'boutique';
    sections: string[];
    contentSchema?: Record<string, unknown> | null;
  };
  isActive: boolean;
  createdAt: string;
}

export interface PlatformWebsiteTemplatePage {
  items: PlatformWebsiteTemplate[];
  total: number;
  limit: number;
  offset: number;
}

export interface PlatformTenantUsage {
  tenantId: string;
  tenantSlug: string;
  tenantStatus: 'active' | 'suspended' | 'closed';
  companyCount: number;
  propertyCount: number;
  bookingCount: number;
  activeSubscriptionCount: number;
}

export interface PlatformTenantUsagePage {
  items: PlatformTenantUsage[];
  total: number;
  limit: number;
  offset: number;
}

export interface PlatformCount {
  key: string;
  count: number;
}

export interface PlatformReport {
  tenantCount: number;
  activeTenantCount: number;
  companyCount: number;
  activeCompanyCount: number;
  suspendedCompanyCount: number;
  propertyCount: number;
  roomCount: number;
  guestCount: number;
  bookingCount: number;
  subscriptionCount: number;
  bookingsByStatus: PlatformCount[];
  subscriptionsByStatus: PlatformCount[];
}

export interface PlatformAuditEvent {
  id: string;
  userId: string | null;
  action: string;
  requestId: string | null;
  details: Record<string, unknown>;
  occurredAt: string;
}

export interface PlatformAuditEventPage {
  items: PlatformAuditEvent[];
  total: number;
  limit: number;
  offset: number;
}

@Injectable({ providedIn: 'root' })
export class PlatformAdministrationService {
  private readonly apiClient = inject(ApiClientService);

  getDashboard(): Observable<PlatformDashboardStats> {
    return this.apiClient.get<PlatformDashboardStats>('/api/v1/super-admin/dashboard');
  }

  listCompanies(filters: CompanyListFilters): Observable<PlatformCompanyPage> {
    const params = new URLSearchParams({
      offset: String(filters.offset),
      limit: String(filters.limit),
    });
    if (filters.status) {
      params.set('status', filters.status);
    }
    if (filters.search) {
      params.set('search', filters.search);
    }

    return this.apiClient.get<PlatformCompanyPage>(
      `/api/v1/super-admin/companies?${params.toString()}`,
    );
  }

  getCompany(tenantId: string): Observable<PlatformCompany> {
    return this.apiClient.get<PlatformCompany>(
      `/api/v1/super-admin/companies/${encodeURIComponent(tenantId)}`,
    );
  }

  updateCompanyStatus(
    tenantId: string,
    status: 'active' | 'suspended',
    reason: string,
  ): Observable<PlatformCompany> {
    return this.apiClient.patch<{ status: 'active' | 'suspended' }, PlatformCompany>(
      `/api/v1/super-admin/companies/${encodeURIComponent(tenantId)}/status`,
      { status },
      { 'X-Admin-Access-Reason': reason },
    );
  }

  listSubscriptionPlans(
    offset: number,
    limit: number,
    active?: boolean,
  ): Observable<PlatformSubscriptionPlanPage> {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (active !== undefined) {
      params.set('active', String(active));
    }
    return this.apiClient.get<PlatformSubscriptionPlanPage>(
      `/api/v1/super-admin/subscription-plans?${params.toString()}`,
    );
  }

  createSubscriptionPlanVersion(
    plan: {
      code: string;
      name: string;
      currency: string;
      price: string;
      billingInterval: 'monthly' | 'annual';
      featureLimits: Record<string, number | boolean>;
    },
    reason: string,
  ): Observable<PlatformSubscriptionPlan> {
    return this.apiClient.post<typeof plan, PlatformSubscriptionPlan>(
      '/api/v1/super-admin/subscription-plans',
      plan,
      { 'X-Admin-Access-Reason': reason },
    );
  }

  setSubscriptionPlanActive(
    planId: string,
    isActive: boolean,
    reason: string,
  ): Observable<PlatformSubscriptionPlan> {
    return this.apiClient.patch<{ isActive: boolean }, PlatformSubscriptionPlan>(
      `/api/v1/super-admin/subscription-plans/${encodeURIComponent(planId)}/status`,
      { isActive },
      { 'X-Admin-Access-Reason': reason },
    );
  }

  listWebsiteTemplates(
    offset: number,
    limit: number,
    active?: boolean,
  ): Observable<PlatformWebsiteTemplatePage> {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (active !== undefined) {
      params.set('active', String(active));
    }
    return this.apiClient.get<PlatformWebsiteTemplatePage>(
      `/api/v1/super-admin/website-templates?${params.toString()}`,
    );
  }

  createWebsiteTemplateVersion(
    template: {
      code: string;
      name: string;
      templateSchema: {
        layout: 'classic' | 'modern' | 'boutique';
        sections: string[];
        contentSchema?: Record<string, unknown> | null;
      };
    },
    reason: string,
  ): Observable<PlatformWebsiteTemplate> {
    return this.apiClient.post<typeof template, PlatformWebsiteTemplate>(
      '/api/v1/super-admin/website-templates',
      template,
      { 'X-Admin-Access-Reason': reason },
    );
  }

  setWebsiteTemplateActive(
    templateId: string,
    isActive: boolean,
    reason: string,
  ): Observable<PlatformWebsiteTemplate> {
    return this.apiClient.patch<{ isActive: boolean }, PlatformWebsiteTemplate>(
      `/api/v1/super-admin/website-templates/${encodeURIComponent(templateId)}/status`,
      { isActive },
      { 'X-Admin-Access-Reason': reason },
    );
  }

  listTenantUsage(
    offset: number,
    limit: number,
    status?: PlatformTenantUsage['tenantStatus'],
    search?: string,
  ): Observable<PlatformTenantUsagePage> {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (status) {
      params.set('status', status);
    }
    if (search?.trim()) {
      params.set('search', search.trim());
    }
    return this.apiClient.get<PlatformTenantUsagePage>(
      `/api/v1/super-admin/usage?${params.toString()}`,
    );
  }

  getPlatformReport(startDate?: string, endDate?: string): Observable<PlatformReport> {
    const params = new URLSearchParams();
    if (startDate) {
      params.set('startDate', startDate);
    }
    if (endDate) {
      params.set('endDate', endDate);
    }
    const query = params.size > 0 ? `?${params.toString()}` : '';
    return this.apiClient.get<PlatformReport>(`/api/v1/super-admin/reports/overview${query}`);
  }

  listAuditEvents(
    offset: number,
    limit: number,
    action?: string,
    actorUserId?: string,
  ): Observable<PlatformAuditEventPage> {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (action?.trim()) {
      params.set('action', action.trim());
    }
    if (actorUserId?.trim()) {
      params.set('userId', actorUserId.trim());
    }
    return this.apiClient.get<PlatformAuditEventPage>(
      `/api/v1/super-admin/audit-logs?${params.toString()}`,
    );
  }
}
