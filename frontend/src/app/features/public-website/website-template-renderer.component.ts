import {
  ChangeDetectionStrategy,
  Component,
  computed,
  ElementRef,
  inject,
  input,
  output,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import { PublicWebsite, WebsiteContactInput } from '../../core/tenant/website-builder.service';

type WebsiteSectionId = 'home' | 'about' | 'stays' | 'amenities' | 'gallery' | 'contact';

@Component({
  selector: 'app-website-template-renderer',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './website-template-renderer.component.html',
  styleUrls: [
    './website-template-renderer.component.scss',
    './website-template-resort.component.scss',
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WebsiteTemplateRendererComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly website = input.required<PublicWebsite>();
  readonly preview = input(false);
  readonly tenantSlug = input('');
  readonly crossOrigin = input<'use-credentials' | null>('use-credentials');
  readonly contactSubmitted = output<WebsiteContactInput>();
  readonly contactMessage = input<string | null>(null);
  readonly supportedLayout = computed(() => {
    const layout = this.website().template.templateSchema.layout;
    return layout === 'classic' ||
      layout === 'modern' ||
      layout === 'boutique' ||
      layout === 'resort'
      ? layout
      : null;
  });
  readonly propertyFacilities = computed(() =>
    this.website().properties.flatMap((property) =>
      property.facilities.map((facility) => ({ ...facility, propertyName: property.name })),
    ),
  );

  readonly contactForm = new FormGroup({
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(200)],
    }),
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(320)],
    }),
    subject: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(200)] }),
    message: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(10000)],
    }),
  });

  submitContact(): void {
    if (this.preview() || this.contactForm.invalid) {
      this.contactForm.markAllAsTouched();
      return;
    }
    this.contactSubmitted.emit(this.contactForm.getRawValue());
  }

  sectionHref(sectionId: WebsiteSectionId): string {
    const slug = this.tenantSlug();
    return slug ? `/${encodeURIComponent(slug)}#${sectionId}` : `#${sectionId}`;
  }

  scrollToSection(event: Event, sectionId: WebsiteSectionId): void {
    event.preventDefault();
    this.host.nativeElement
      .querySelector<HTMLElement>(`#${sectionId}`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}
