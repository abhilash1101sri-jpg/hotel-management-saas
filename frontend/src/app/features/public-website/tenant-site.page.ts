import { ChangeDetectionStrategy, Component, effect, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { catchError, EMPTY, map, switchMap, tap } from 'rxjs';
import { TenantContextService } from '../../core/tenant/tenant-context.service';
import {
  PublicWebsite,
  WebsiteBuilderService,
  WebsiteContactInput,
} from '../../core/tenant/website-builder.service';
import { WebsiteTemplateRendererComponent } from './website-template-renderer.component';

@Component({
  selector: 'app-tenant-site-page',
  standalone: true,
  imports: [WebsiteTemplateRendererComponent],
  templateUrl: './tenant-site.page.html',
  styleUrl: './tenant-site.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TenantSitePage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly tenantContext = inject(TenantContextService);
  private readonly websites = inject(WebsiteBuilderService);

  readonly tenantSlug = toSignal(
    this.route.paramMap.pipe(map((params) => params.get('tenantSlug') ?? '')),
    { initialValue: this.route.snapshot.paramMap.get('tenantSlug') ?? '' },
  );
  readonly website = signal<PublicWebsite | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal<string | null>(null);
  readonly contactMessage = signal<string | null>(null);

  constructor() {
    effect(() => this.tenantContext.setTenantSlug(this.tenantSlug()));
  }

  ngOnInit(): void {
    this.route.paramMap
      .pipe(
        map((params) => params.get('tenantSlug') ?? ''),
        tap(() => {
          this.loading.set(true);
          this.errorMessage.set(null);
          this.website.set(null);
          this.contactMessage.set(null);
        }),
        switchMap((slug) =>
          this.websites.getPublicWebsite(slug).pipe(
            catchError(() => {
              this.errorMessage.set('This company has not published a website.');
              this.loading.set(false);
              return EMPTY;
            }),
          ),
        ),
      )
      .subscribe({
        next: (website) => {
          this.website.set(website);
          this.loading.set(false);
        },
      });
  }

  submitContact(payload: WebsiteContactInput): void {
    this.contactMessage.set(null);
    this.websites.submitContact(this.tenantSlug(), payload).subscribe({
      next: (response) => this.contactMessage.set(response.message),
      error: () => this.contactMessage.set('Your message could not be sent. Please try again.'),
    });
  }
}
