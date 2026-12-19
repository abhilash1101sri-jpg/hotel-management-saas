export interface LoginCredentials {
  email: string;
  password: string;
}

export interface AuthenticatedUser {
  id: string;
  email: string;
  displayName: string;
}

export interface TenantMembership {
  tenantId: string;
  tenantSlug: string;
  companyId: string;
  companyName: string;
}

export interface LoginResponse {
  user: AuthenticatedUser;
  memberships: TenantMembership[];
  selectedTenantId: string | null;
  isPlatformAdmin: boolean;
  mustChangePassword: boolean;
}

export interface AuthMessage {
  message: string;
}

export interface PasswordResetRequest {
  email: string;
}

export interface PasswordReset {
  token: string;
  newPassword: string;
}
