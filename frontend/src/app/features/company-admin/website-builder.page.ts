import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { catchError, concatMap, from, map, of, switchMap, toArray } from 'rxjs';

import {
  PublicWebsite,
  WebsiteAsset,
  WebsiteBuilderService,
  WebsiteContactSubmission,
  WebsiteContent,
  WebsiteEditor,
  WebsiteGalleryImage,
  WebsitePropertyImage,
  WebsiteRoomImage,
} from '../../core/tenant/website-builder.service';
import { WebsiteTemplateRendererComponent } from '../public-website/website-template-renderer.component';

const EMPTY_CONTENT: WebsiteContent = {
  heroTitle: '',
  heroSubtitle: '',
  aboutHtml: '',
  contactEmail: null,
  contactPhone: null,
  contactAddress: null,
  logoAssetId: null,
  bannerAssetId: null,
  gallery: [],
  propertyImages: [],
  roomImages: [],
};

@Component({
  selector: 'app-company-website-builder-page',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, WebsiteTemplateRendererComponent],
  templateUrl: './website-builder.page.html',
  styleUrl: './website-builder.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WebsiteBuilderPage implements OnInit {
  private readonly websites = inject(WebsiteBuilderService);

  readonly form = new FormGroup({
    heroTitle: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(120)],
    }),
    heroSubtitle: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(240)],
    }),
    aboutHtml: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(12000)],
    }),
    contactEmail: new FormControl('', {
      nonNullable: true,
      validators: [Validators.email, Validators.maxLength(320)],
    }),
    contactPhone: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(40)],
    }),
    contactAddress: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(500)],
    }),
  });
  readonly editor = signal<WebsiteEditor | null>(null);
  readonly selectedTemplateId = signal('');
  readonly gallery = signal<WebsiteGalleryImage[]>([]);
  readonly propertyImages = signal<WebsitePropertyImage[]>([]);
  readonly roomImages = signal<WebsiteRoomImage[]>([]);
  readonly contactSubmissions = signal<WebsiteContactSubmission[]>([]);
  readonly contactsError = signal<string | null>(null);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly uploadInProgress = signal<'logo' | 'banner' | 'gallery' | null>(null);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);
  readonly selectedTemplate = computed(
    () =>
      this.editor()?.templates.find((template) => template.id === this.selectedTemplateId()) ??
      null,
  );
  readonly previewWebsite = computed((): PublicWebsite | null => {
    const editor = this.editor();
    const template = this.selectedTemplate();
    if (!editor || !template) {
      return null;
    }
    const form = this.form.getRawValue();
    const assets = editor.website?.assets ?? [];
    const assetUrl = (assetId: string | null): string | null =>
      assets.find((asset) => asset.id === assetId)?.url ?? null;
    const rawContent = editor.website?.draftContent ?? EMPTY_CONTENT;
    const propertyImages = new Map(
      this.propertyImages().map((image) => [image.propertyId, image.assetId]),
    );
    const roomImages = new Map<string, WebsiteRoomImage[]>();
    for (const image of this.roomImages()) {
      const key = `${image.propertyId}:${image.roomTypeId}`;
      roomImages.set(key, [...(roomImages.get(key) ?? []), image]);
    }
    const imageAltText = (assetId: string | null, fallback: string): string =>
      this.gallery().find((image) => image.assetId === assetId)?.altText ?? fallback;
    const content = {
      heroTitle: form.heroTitle,
      heroSubtitle: form.heroSubtitle,
      aboutHtml: form.aboutHtml,
      contactEmail: form.contactEmail || null,
      contactPhone: form.contactPhone || null,
      contactAddress: form.contactAddress || null,
      logoUrl: assetUrl(rawContent.logoAssetId),
      bannerUrl: assetUrl(rawContent.bannerAssetId),
      gallery: this.gallery()
        .map((image) => ({
          url: assetUrl(image.assetId),
          altText: image.altText,
        }))
        .filter((image): image is { url: string; altText: string } => image.url !== null),
    };
    return {
      companyName: editor.companyName,
      brandPrimaryColor: editor.brandPrimaryColor,
      brandAccentColor: editor.brandAccentColor,
      template,
      content,
      properties: editor.properties.map((property) => {
        const propertyAssetId = propertyImages.get(property.id) ?? null;
        return {
          ...property,
          imageUrl: assetUrl(propertyAssetId),
          imageAltText: imageAltText(propertyAssetId, property.name),
          roomTypes: property.roomTypes.map((roomType) => {
            const assignedImages = roomImages.get(`${property.id}:${roomType.id}`) ?? [];
            const images = assignedImages
              .map((image) => ({
                url: assetUrl(image.assetId),
                altText: image.altText || imageAltText(image.assetId, roomType.name),
              }))
              .filter((image): image is { url: string; altText: string } => image.url !== null);
            const featuredImage = images[0] ?? null;
            return {
              ...roomType,
              imageUrl: featuredImage?.url ?? null,
              imageAltText: featuredImage?.altText ?? null,
              images,
            };
          }),
        };
      }),
    };
  });
  readonly publicWebsiteUrl = computed(() => {
    const slug = this.editor()?.tenantSlug;
    return slug ? `/${encodeURIComponent(slug)}/` : null;
  });

  ngOnInit(): void {
    this.loadEditor();
  }

  saveDraft(): void {
    this.saveOrPublish(false);
  }

  publish(): void {
    this.saveOrPublish(true);
  }

  upload(kind: 'logo' | 'banner', event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.files?.length) {
      return;
    }
    const [file] = input.files;
    input.value = '';
    if (!this.editor()?.website) {
      this.errorMessage.set('Save a website draft before uploading images.');
      return;
    }
    this.uploadInProgress.set(kind);
    this.errorMessage.set(null);
    this.websites.uploadAsset(kind, file).subscribe({
      next: (asset) => {
        this.addAsset(asset);
        if (kind === 'logo') {
          this.setDraftAsset('logo', asset.id);
        } else {
          this.setDraftAsset('banner', asset.id);
        }
        this.successMessage.set(`${kind} uploaded.`);
        this.uploadInProgress.set(null);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.uploadInProgress.set(null);
      },
    });
  }

  uploadRoomImages(propertyId: string, roomTypeId: string, event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.files?.length) {
      return;
    }
    const files = Array.from(input.files);
    input.value = '';
    if (this.roomImages().length + files.length > 300) {
      this.errorMessage.set('A maximum of 300 room photos can be assigned to a website.');
      return;
    }
    this.uploadImageFiles(
      files,
      (uploaded) =>
        this.roomImages.update((images) => [
          ...images,
          ...uploaded.map(({ file, asset }) => ({
            propertyId,
            roomTypeId,
            assetId: asset.id,
            altText: this.defaultAltText(file.name),
          })),
        ]),
      'room photo',
    );
  }

  uploadGalleryImages(event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.files?.length) {
      return;
    }
    const files = Array.from(input.files);
    input.value = '';
    if (this.gallery().length + files.length > 20) {
      this.errorMessage.set('A maximum of 20 gallery images is allowed. Select fewer images.');
      return;
    }
    this.uploadImageFiles(
      files,
      (uploaded) =>
        this.gallery.update((images) => [
          ...images,
          ...uploaded.map(({ file, asset }) => ({
            assetId: asset.id,
            altText: this.defaultAltText(file.name),
          })),
        ]),
      'gallery image',
    );
  }

  removeImage(kind: 'logo' | 'banner'): void {
    this.setDraftAsset(kind, null);
  }

  selectTemplate(event: Event): void {
    const select = event.target;
    if (select instanceof HTMLSelectElement) {
      this.selectedTemplateId.set(select.value);
    }
  }

  removeGalleryImage(index: number): void {
    this.gallery.update((images) => images.filter((_, currentIndex) => currentIndex !== index));
  }

  propertyImageAssetId(propertyId: string): string {
    return this.propertyImages().find((image) => image.propertyId === propertyId)?.assetId ?? '';
  }

  roomImagesFor(propertyId: string, roomTypeId: string): WebsiteRoomImage[] {
    return this.roomImages().filter(
      (image) => image.propertyId === propertyId && image.roomTypeId === roomTypeId,
    );
  }

  removeRoomImage(propertyId: string, roomTypeId: string, assetId: string): void {
    this.roomImages.update((images) =>
      images.filter(
        (image) =>
          image.propertyId !== propertyId ||
          image.roomTypeId !== roomTypeId ||
          image.assetId !== assetId,
      ),
    );
  }

  updateRoomImageAlt(propertyId: string, roomTypeId: string, assetId: string, event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) {
      return;
    }
    this.roomImages.update((images) =>
      images.map((image) =>
        image.propertyId === propertyId &&
        image.roomTypeId === roomTypeId &&
        image.assetId === assetId
          ? { ...image, altText: input.value }
          : image,
      ),
    );
  }

  setPropertyImage(propertyId: string, event: Event): void {
    const select = event.target;
    if (!(select instanceof HTMLSelectElement)) {
      return;
    }
    this.propertyImages.update((images) => [
      ...images.filter((image) => image.propertyId !== propertyId),
      ...(select.value ? [{ propertyId, assetId: select.value }] : []),
    ]);
  }

  updateGalleryAlt(index: number, event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) {
      return;
    }
    this.gallery.update((images) =>
      images.map((image, currentIndex) =>
        currentIndex === index ? { ...image, altText: input.value } : image,
      ),
    );
  }

  rollback(versionId: string): void {
    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.websites.rollback(versionId).subscribe({
      next: (editor) => {
        this.applyEditor(editor);
        this.successMessage.set('A new draft has been created from the selected version.');
        this.saving.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.saving.set(false);
      },
    });
  }

  assetUrl(assetId: string | null): string | null {
    return this.editor()?.website?.assets.find((asset) => asset.id === assetId)?.url ?? null;
  }

  private saveOrPublish(shouldPublish: boolean): void {
    const templateId = this.selectedTemplateId();
    if (this.form.invalid || !templateId || this.saving()) {
      this.form.markAllAsTouched();
      if (!templateId) {
        this.errorMessage.set('Select an available website template.');
      }
      return;
    }
    this.saving.set(true);
    this.errorMessage.set(null);
    this.successMessage.set(null);
    const content = this.getContent();
    this.websites
      .saveDraft(templateId, content)
      .pipe(
        switchMap((editor) => {
          this.applyEditor(editor);
          return shouldPublish
            ? this.websites.publish().pipe(switchMap(() => this.websites.getEditor()))
            : of(editor);
        }),
      )
      .subscribe({
        next: (editor) => {
          this.applyEditor(editor);
          this.successMessage.set(
            shouldPublish ? 'Website published successfully.' : 'Website draft saved.',
          );
          this.saving.set(false);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.messageFrom(error));
          this.saving.set(false);
        },
      });
  }

  private getContent(): WebsiteContent {
    const value = this.form.getRawValue();
    return {
      ...value,
      contactEmail: value.contactEmail || null,
      contactPhone: value.contactPhone || null,
      contactAddress: value.contactAddress || null,
      logoAssetId: this.editor()?.website?.draftContent?.logoAssetId ?? null,
      bannerAssetId: this.editor()?.website?.draftContent?.bannerAssetId ?? null,
      gallery: this.gallery(),
      propertyImages: this.propertyImages(),
      roomImages: this.roomImages(),
    };
  }

  private loadEditor(): void {
    this.loading.set(true);
    this.websites.getEditor().subscribe({
      next: (editor) => {
        this.applyEditor(editor);
        this.loadContactSubmissions();
        this.loading.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.messageFrom(error));
        this.loading.set(false);
      },
    });
  }

  private loadContactSubmissions(): void {
    this.websites.getContactSubmissions().subscribe({
      next: (submissions) => this.contactSubmissions.set(submissions),
      error: (error: unknown) => this.contactsError.set(this.messageFrom(error)),
    });
  }

  private applyEditor(editor: WebsiteEditor): void {
    this.editor.set(editor);
    const templateId = editor.website?.templateId ?? editor.templates[0]?.id ?? '';
    this.selectedTemplateId.set(templateId);
    const content = editor.website?.draftContent ?? EMPTY_CONTENT;
    this.form.patchValue({
      heroTitle: content.heroTitle,
      heroSubtitle: content.heroSubtitle,
      aboutHtml: content.aboutHtml,
      contactEmail: content.contactEmail ?? '',
      contactPhone: content.contactPhone ?? '',
      contactAddress: content.contactAddress ?? '',
    });
    this.gallery.set(content.gallery);
    this.propertyImages.set(content.propertyImages);
    this.roomImages.set(content.roomImages);
  }

  private setDraftAsset(kind: 'logo' | 'banner', assetId: string | null): void {
    const website = this.editor()?.website;
    if (!website) {
      return;
    }
    const content = website.draftContent ?? EMPTY_CONTENT;
    const draftContent =
      kind === 'logo'
        ? { ...content, logoAssetId: assetId }
        : { ...content, bannerAssetId: assetId };
    this.editor.update((editor) =>
      editor?.website ? { ...editor, website: { ...editor.website, draftContent } } : editor,
    );
  }

  private addAsset(asset: WebsiteAsset): void {
    this.editor.update((editor) =>
      editor?.website
        ? {
            ...editor,
            website: {
              ...editor.website,
              assets: [asset, ...editor.website.assets.filter((item) => item.id !== asset.id)],
            },
          }
        : editor,
    );
  }

  private defaultAltText(filename: string): string {
    return (
      filename
        .replace(/\.[^.]+$/, '')
        .replace(/[-_]+/g, ' ')
        .trim() || 'Hotel gallery image'
    );
  }

  private uploadImageFiles(
    files: File[],
    assignUploadedImages: (uploaded: Array<{ file: File; asset: WebsiteAsset }>) => void,
    successLabel: string,
  ): void {
    if (!this.editor()?.website) {
      this.errorMessage.set('Save a website draft before uploading images.');
      return;
    }
    this.uploadInProgress.set('gallery');
    this.errorMessage.set(null);
    this.successMessage.set(null);
    from(files)
      .pipe(
        concatMap((file) =>
          this.websites.uploadAsset('gallery', file).pipe(
            map((asset) => ({ file, asset })),
            catchError((error: unknown) => of({ file, error })),
          ),
        ),
        toArray(),
      )
      .subscribe({
        next: (results) => {
          const uploaded = results.filter(
            (result): result is { file: File; asset: WebsiteAsset } => 'asset' in result,
          );
          const failed = results.filter(
            (result): result is { file: File; error: unknown } => 'error' in result,
          );
          uploaded.forEach(({ asset }) => this.addAsset(asset));
          assignUploadedImages(uploaded);
          if (uploaded.length > 0) {
            this.successMessage.set(
              `${uploaded.length} ${successLabel}${uploaded.length === 1 ? '' : 's'} uploaded.`,
            );
          }
          if (failed.length > 0) {
            this.errorMessage.set(
              `${failed.length} photo upload${failed.length === 1 ? '' : 's'} failed. ${this.messageFrom(failed[0].error)}`,
            );
          }
          this.uploadInProgress.set(null);
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.messageFrom(error));
          this.uploadInProgress.set(null);
        },
      });
  }

  private messageFrom(error: unknown): string {
    return typeof error === 'object' &&
      error !== null &&
      'message' in error &&
      typeof error.message === 'string'
      ? error.message
      : 'The website request failed.';
  }
}
