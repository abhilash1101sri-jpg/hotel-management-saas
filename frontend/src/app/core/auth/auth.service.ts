import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';
import { AuthMessage, LoginResponse, PasswordReset, PasswordResetRequest } from './auth.models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly apiClient = inject(ApiClientService);

  login(credentials: { email: string; password: string }): Observable<LoginResponse> {
    return this.apiClient.post<typeof credentials, LoginResponse>(
      '/api/v1/auth/login',
      credentials,
    );
  }

  selectTenant(tenantId: string): Observable<AuthMessage> {
    return this.apiClient.post<{ tenantId: string }, AuthMessage>('/api/v1/auth/select-tenant', {
      tenantId,
    });
  }

  me(): Observable<LoginResponse> {
    return this.apiClient.get<LoginResponse>('/api/v1/auth/me');
  }

  logout(): Observable<AuthMessage> {
    return this.apiClient.post<Record<string, never>, AuthMessage>('/api/v1/auth/logout', {});
  }

  changePassword(currentPassword: string, newPassword: string): Observable<AuthMessage> {
    return this.apiClient.post<{ currentPassword: string; newPassword: string }, AuthMessage>(
      '/api/v1/auth/change-password',
      { currentPassword, newPassword },
    );
  }

  requestPasswordReset(email: string): Observable<AuthMessage> {
    return this.apiClient.post<PasswordResetRequest, AuthMessage>('/api/v1/auth/forgot-password', {
      email,
    });
  }

  resetPassword(token: string, newPassword: string): Observable<AuthMessage> {
    return this.apiClient.post<PasswordReset, AuthMessage>('/api/v1/auth/reset-password', {
      token,
      newPassword,
    });
  }
}
