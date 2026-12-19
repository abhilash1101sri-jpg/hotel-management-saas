import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class TenantContextService {
  private readonly currentTenantSlug = signal<string | null>(null);

  readonly tenantSlug = this.currentTenantSlug.asReadonly();

  setTenantSlug(slug: string | null): void {
    this.currentTenantSlug.set(slug);
  }
}
