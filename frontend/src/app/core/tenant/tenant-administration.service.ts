import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export interface ProvisionTenantRequest {
  tenantSlug: string;
  legalName: string;
  displayName: string;
  ownerEmail: string;
  ownerDisplayName: string;
  temporaryPassword: string;
}

export interface ProvisionedTenant {
  tenantId: string;
  tenantSlug: string;
  companyId: string;
  ownerUserId: string;
}

export interface TenantMember {
  membershipId: string;
  userId: string;
  email: string;
  displayName: string;
  status: string;
  roleCode: string | null;
}

export type TenantRoleCode =
  | 'tenant_staff'
  | 'housekeeping_staff'
  | 'housekeeping_manager'
  | 'maintenance_staff'
  | 'maintenance_manager';

export const TENANT_ROLE_OPTIONS: readonly { code: TenantRoleCode; label: string }[] = [
  { code: 'tenant_staff', label: 'General staff' },
  { code: 'housekeeping_staff', label: 'Housekeeping staff' },
  { code: 'housekeeping_manager', label: 'Housekeeping manager' },
  { code: 'maintenance_staff', label: 'Maintenance staff' },
  { code: 'maintenance_manager', label: 'Maintenance manager' },
];

export interface CreateTenantStaffAccountRequest {
  displayName: string;
  email: string;
  temporaryPassword: string;
  roleCode: TenantRoleCode;
}

@Injectable({ providedIn: 'root' })
export class TenantAdministrationService {
  private readonly apiClient = inject(ApiClientService);

  provisionTenant(payload: ProvisionTenantRequest, reason: string): Observable<ProvisionedTenant> {
    return this.apiClient.post<ProvisionTenantRequest, ProvisionedTenant>(
      '/api/v1/super-admin/tenants',
      payload,
      { 'X-Admin-Access-Reason': reason },
    );
  }

  listMembers(): Observable<TenantMember[]> {
    return this.apiClient
      .get<{ members: TenantMember[] }>('/api/v1/tenants/members')
      .pipe(map((response) => response.members));
  }

  addMember(email: string, roleCode: TenantRoleCode): Observable<TenantMember> {
    return this.apiClient.post<{ email: string; roleCode: TenantRoleCode }, TenantMember>(
      '/api/v1/tenants/members',
      { email, roleCode },
    );
  }

  createStaffAccount(payload: CreateTenantStaffAccountRequest): Observable<TenantMember> {
    return this.apiClient.post<CreateTenantStaffAccountRequest, TenantMember>(
      '/api/v1/tenants/staff-accounts',
      payload,
    );
  }

  assignMemberRole(userId: string, roleCode: TenantRoleCode): Observable<TenantMember> {
    return this.apiClient.patch<{ roleCode: TenantRoleCode }, TenantMember>(
      `/api/v1/tenants/members/${encodeURIComponent(userId)}/role`,
      { roleCode },
    );
  }
}
