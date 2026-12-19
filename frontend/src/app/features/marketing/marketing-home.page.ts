import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import {
  PublicCompanyListing,
  WebsiteBuilderService,
} from '../../core/tenant/website-builder.service';

@Component({
  selector: 'app-marketing-home-page',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './marketing-home.page.html',
  styleUrl: './marketing-home.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MarketingHomePage implements OnInit {
  private readonly websites = inject(WebsiteBuilderService);

  readonly publicCompanies = signal<PublicCompanyListing[]>([]);
  readonly directoryLoading = signal(true);
  readonly directoryError = signal<string | null>(null);

  ngOnInit(): void {
    this.loadDirectory();
  }

  loadDirectory(): void {
    this.directoryLoading.set(true);
    this.directoryError.set(null);
    this.websites.getPublicCompanyDirectory().subscribe({
      next: (companies) => {
        this.publicCompanies.set(companies);
        this.directoryLoading.set(false);
      },
      error: () => {
        this.directoryError.set('The hotel directory could not be loaded. Please try again.');
        this.directoryLoading.set(false);
      },
    });
  }
}
