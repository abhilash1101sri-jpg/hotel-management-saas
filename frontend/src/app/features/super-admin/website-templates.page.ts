import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';

import {
  PlatformAdministrationService,
  PlatformWebsiteTemplate,
} from '../../core/tenant/platform-administration.service';

const ALLOWED_SECTIONS = new Set([
  'hero',
  'about',
  'rooms',
  'amenities',
  'gallery',
  'location',
  'contact',
  'booking',
]);

const LAYOUT_LABELS = {
  classic: 'Heritage',
  modern: 'Professional',
  boutique: 'Signature',
} as const;

@Component({
  selector: 'app-website-templates-page',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './website-templates.page.html',
  styleUrl: './website-templates.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WebsiteTemplatesPage implements OnInit {
  private readonly platformAdministration = inject(PlatformAdministrationService);

  layoutName(layout: PlatformWebsiteTemplate['templateSchema']['layout']): string {
    return LAYOUT_LABELS[layout];
  }

  readonly templateForm = new FormGroup({
    code: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.minLength(2),
        Validators.maxLength(50),
        Validators.pattern(/^[a-zA-Z0-9][a-zA-Z0-9-]*$/),
      ],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(100)],
    }),
    layout: new FormControl<'classic' | 'modern' | 'boutique'>('modern', { nonNullable: true }),
    sections: new FormControl('hero, rooms, amenities, gallery, location, contact, booking', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    reason: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(8), Validators.maxLength(500)],
    }),
  });
  readonly templates = signal<PlatformWebsiteTemplate[]>([]);
  readonly total = signal(0);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadTemplates();
  }

  createVersion(): void {
    if (this.templateForm.invalid || this.saving()) {
      this.templateForm.markAllAsTouched();
      return;
    }
    const values = this.templateForm.getRawValue();
    const sections = [
      ...new Set(values.sections.split(',').map((section) => section.trim())),
    ].filter(Boolean);
    if (
      sections.length === 0 ||
      sections.length > ALLOWED_SECTIONS.size ||
      sections.some((section) => !ALLOWED_SECTIONS.has(section))
    ) {
      this.errorMessage.set('Choose one or more supported website sections.');
      return;
    }

    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.platformAdministration
      .createWebsiteTemplateVersion(
        {
          code: values.code.trim().toLowerCase(),
          name: values.name.trim(),
          templateSchema: { layout: values.layout, sections },
        },
        values.reason.trim(),
      )
      .subscribe({
        next: (template) => {
          this.successMessage.set(`${template.name} version ${template.version} was created.`);
          this.templateForm.controls.reason.reset();
          this.saving.set(false);
          this.loadTemplates();
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.saving.set(false);
        },
      });
  }

  toggleTemplate(template: PlatformWebsiteTemplate): void {
    const reason = this.templateForm.controls.reason.value.trim();
    if (reason.length < 8 || this.saving()) {
      this.errorMessage.set('Enter an administrative reason of at least 8 characters.');
      return;
    }
    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.platformAdministration
      .setWebsiteTemplateActive(template.id, !template.isActive, reason)
      .subscribe({
        next: (updatedTemplate) => {
          this.successMessage.set(
            `${updatedTemplate.name} version ${updatedTemplate.version} is now ${
              updatedTemplate.isActive ? 'active' : 'inactive'
            }.`,
          );
          this.templateForm.controls.reason.reset();
          this.saving.set(false);
          this.loadTemplates();
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.errorMessageFrom(error));
          this.saving.set(false);
        },
      });
  }

  private loadTemplates(): void {
    this.loading.set(true);
    this.platformAdministration.listWebsiteTemplates(0, 100).subscribe({
      next: (page) => {
        this.templates.set(page.items);
        this.total.set(page.total);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.errorMessageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private errorMessageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The website template request failed. Please try again.';
  }
}
