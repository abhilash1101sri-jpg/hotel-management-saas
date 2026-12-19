import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

declare global {
  interface Window {
    __HOTEL_SAAS_CONFIG__?: {
      apiBaseUrl: string;
    };
  }
}

@Injectable({ providedIn: 'root' })
export class ApiClientService {
  private readonly http = inject(HttpClient);

  get<TResponse>(url: string): Observable<TResponse> {
    return this.http.get<TResponse>(this.resolveUrl(url), { withCredentials: true });
  }

  download(url: string): Observable<Blob> {
    return this.http.get(this.resolveUrl(url), {
      withCredentials: true,
      responseType: 'blob',
    });
  }

  post<TRequest, TResponse>(
    url: string,
    request: TRequest,
    headers?: Record<string, string>,
  ): Observable<TResponse> {
    return this.http.post<TResponse>(this.resolveUrl(url), request, {
      withCredentials: true,
      ...(headers ? { headers } : {}),
    });
  }

  put<TRequest, TResponse>(url: string, request: TRequest): Observable<TResponse> {
    return this.http.put<TResponse>(this.resolveUrl(url), request, { withCredentials: true });
  }

  patch<TRequest, TResponse>(
    url: string,
    request: TRequest,
    headers?: Record<string, string>,
  ): Observable<TResponse> {
    return this.http.patch<TResponse>(this.resolveUrl(url), request, {
      withCredentials: true,
      ...(headers ? { headers } : {}),
    });
  }

  delete<TResponse>(url: string): Observable<TResponse> {
    return this.http.delete<TResponse>(this.resolveUrl(url), { withCredentials: true });
  }

  private resolveUrl(url: string): string {
    if (/^https?:\/\//i.test(url)) {
      return url;
    }

    const apiBaseUrl = window.__HOTEL_SAAS_CONFIG__?.apiBaseUrl;
    if (!apiBaseUrl) {
      return url;
    }

    return new URL(url, `${apiBaseUrl.replace(/\/+$/, '')}/`).toString();
  }
}
