import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export interface WebsiteGalleryImage {
  assetId: string;
  altText: string;
}

export interface WebsitePropertyImage {
  propertyId: string;
  assetId: string;
}

export interface WebsiteRoomImage {
  propertyId: string;
  roomTypeId: string;
  assetId: string;
  altText: string;
}

export interface WebsiteContent {
  heroTitle: string;
  heroSubtitle: string;
  aboutHtml: string;
  contactEmail: string | null;
  contactPhone: string | null;
  contactAddress: string | null;
  logoAssetId: string | null;
  bannerAssetId: string | null;
  gallery: WebsiteGalleryImage[];
  propertyImages: WebsitePropertyImage[];
  roomImages: WebsiteRoomImage[];
}

export interface WebsiteTemplate {
  id: string;
  code: string;
  version: number;
  name: string;
  templateSchema: {
    layout: string;
    sections: string[];
    contentSchema?: Record<string, unknown> | null;
  };
}

export interface WebsiteAsset {
  id: string;
  kind: 'logo' | 'banner' | 'gallery';
  mediaType: string;
  originalFilename: string;
  byteLength: number;
  url: string;
}

export interface WebsiteVersion {
  id: string;
  versionNumber: number;
  status: 'draft' | 'published' | 'archived';
  createdAt: string;
  publishedAt: string | null;
}

export interface WebsiteContactSubmission {
  id: string;
  name: string;
  email: string;
  subject: string | null;
  message: string;
  submittedAt: string;
}

export interface PublicRoomType {
  id: string;
  name: string;
  description: string | null;
  baseOccupancy: number;
  maxOccupancy: number;
  roomCount: number;
  imageUrl: string | null;
  imageAltText: string | null;
  images: PublicRoomImage[];
}

export interface PublicRoomImage {
  url: string;
  altText: string;
}

export interface PublicFacility {
  name: string;
  description: string | null;
}

export interface PublicProperty {
  id: string;
  name: string;
  address: string | null;
  city: string | null;
  region: string | null;
  countryCode: string | null;
  imageUrl: string | null;
  imageAltText: string | null;
  roomTypes: PublicRoomType[];
  facilities: PublicFacility[];
}

export interface WebsiteEditorState {
  id: string;
  templateId: string;
  status: 'draft' | 'published' | 'disabled';
  draftVersionId: string | null;
  publishedVersionId: string | null;
  draftContent: WebsiteContent | null;
  assets: WebsiteAsset[];
  versions: WebsiteVersion[];
}

export interface WebsiteEditor {
  templates: WebsiteTemplate[];
  website: WebsiteEditorState | null;
  companyName: string;
  brandPrimaryColor: string | null;
  brandAccentColor: string | null;
  tenantSlug: string;
  properties: PublicProperty[];
}

export interface PublicWebsiteContent extends Omit<
  WebsiteContent,
  'gallery' | 'logoAssetId' | 'bannerAssetId' | 'propertyImages' | 'roomImages'
> {
  logoUrl: string | null;
  bannerUrl: string | null;
  gallery: Array<{ url: string; altText: string }>;
}

export interface PublicWebsite {
  companyName: string;
  brandPrimaryColor: string | null;
  brandAccentColor: string | null;
  template: Pick<WebsiteTemplate, 'id' | 'code' | 'version' | 'name' | 'templateSchema'>;
  content: PublicWebsiteContent;
  properties: PublicProperty[];
}

export interface PublicCompanyListing {
  tenantSlug: string;
  companyName: string;
  heroTitle: string;
  heroSubtitle: string;
  brandPrimaryColor: string | null;
  brandAccentColor: string | null;
}

export interface WebsiteContactInput {
  name: string;
  email: string;
  subject: string;
  message: string;
}

@Injectable({ providedIn: 'root' })
export class WebsiteBuilderService {
  private readonly apiClient = inject(ApiClientService);
  private readonly companyBaseUrl = '/api/v1/company-admin/website';
  private readonly publicBaseUrl = '/api/v1/public/websites';

  getEditor(): Observable<WebsiteEditor> {
    return this.apiClient.get<WebsiteEditor>(this.companyBaseUrl).pipe(
      map((editor) => ({
        ...editor,
        website: editor.website
          ? {
              ...editor.website,
              assets: editor.website.assets.map((asset) => ({
                ...asset,
                url: this.resolveApiUrl(asset.url),
              })),
            }
          : null,
      })),
    );
  }

  saveDraft(templateId: string, content: WebsiteContent): Observable<WebsiteEditor> {
    return this.apiClient
      .put<{ templateId: string; content: WebsiteContent }, WebsiteEditor>(this.companyBaseUrl, {
        templateId,
        content,
      })
      .pipe(map((editor) => this.withResolvedAssetUrls(editor)));
  }

  publish(): Observable<{ websiteId: string; version: WebsiteVersion }> {
    return this.apiClient.post<
      Record<string, never>,
      { websiteId: string; version: WebsiteVersion }
    >(`${this.companyBaseUrl}/publish`, {});
  }

  rollback(versionId: string): Observable<WebsiteEditor> {
    return this.apiClient
      .post<{ versionId: string }, WebsiteEditor>(`${this.companyBaseUrl}/rollback`, {
        versionId,
      })
      .pipe(map((editor) => this.withResolvedAssetUrls(editor)));
  }

  getContactSubmissions(): Observable<WebsiteContactSubmission[]> {
    return this.apiClient.get<WebsiteContactSubmission[]>(`${this.companyBaseUrl}/contacts`);
  }

  uploadAsset(kind: WebsiteAsset['kind'], file: File): Observable<WebsiteAsset> {
    const formData = new FormData();
    formData.append('file', file, file.name);
    formData.append('kind', kind);
    return this.apiClient
      .post<FormData, WebsiteAsset>(`${this.companyBaseUrl}/assets`, formData)
      .pipe(map((asset) => ({ ...asset, url: this.resolveApiUrl(asset.url) })));
  }

  getAssetUrl(assetId: string): string {
    return this.resolveApiUrl(
      `${this.companyBaseUrl}/assets/${encodeURIComponent(assetId)}/content`,
    );
  }

  getPublicWebsite(tenantSlug: string): Observable<PublicWebsite> {
    return this.apiClient
      .get<PublicWebsite>(`${this.publicBaseUrl}/${encodeURIComponent(tenantSlug)}`)
      .pipe(
        map((website) => ({
          ...website,
          content: {
            ...website.content,
            logoUrl: website.content.logoUrl ? this.resolveApiUrl(website.content.logoUrl) : null,
            bannerUrl: website.content.bannerUrl
              ? this.resolveApiUrl(website.content.bannerUrl)
              : null,
            gallery: website.content.gallery.map((image) => ({
              ...image,
              url: this.resolveApiUrl(image.url),
            })),
          },
          properties: website.properties.map((property) => ({
            ...property,
            imageUrl: property.imageUrl ? this.resolveApiUrl(property.imageUrl) : null,
            roomTypes: property.roomTypes.map((roomType) => ({
              ...roomType,
              imageUrl: roomType.imageUrl ? this.resolveApiUrl(roomType.imageUrl) : null,
              images: roomType.images.map((image) => ({
                ...image,
                url: this.resolveApiUrl(image.url),
              })),
            })),
          })),
        })),
      );
  }

  getPublicCompanyDirectory(): Observable<PublicCompanyListing[]> {
    return this.apiClient
      .get<{ items: PublicCompanyListing[] }>(`${this.publicBaseUrl}/directory`)
      .pipe(map((response) => response.items));
  }

  submitContact(tenantSlug: string, payload: WebsiteContactInput): Observable<{ message: string }> {
    return this.apiClient.post<WebsiteContactInput, { message: string }>(
      `${this.publicBaseUrl}/${encodeURIComponent(tenantSlug)}/contact`,
      payload,
    );
  }

  resolveApiUrl(path: string): string {
    const apiBaseUrl = window.__HOTEL_SAAS_CONFIG__?.apiBaseUrl;
    return apiBaseUrl ? new URL(path, `${apiBaseUrl.replace(/\/+$/, '')}/`).toString() : path;
  }

  private withResolvedAssetUrls(editor: WebsiteEditor): WebsiteEditor {
    return {
      ...editor,
      website: editor.website
        ? {
            ...editor.website,
            assets: editor.website.assets.map((asset) => ({
              ...asset,
              url: this.resolveApiUrl(asset.url),
            })),
          }
        : null,
    };
  }
}
