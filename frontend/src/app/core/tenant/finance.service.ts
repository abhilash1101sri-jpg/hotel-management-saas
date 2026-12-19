import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiClientService } from '../services/api-client.service';

export type FinancePermission =
  | 'finance.read'
  | 'finance.manage'
  | 'finance.refunds.manage'
  | 'finance.invoices.manage'
  | 'finance.expenses.manage';

export interface FinanceCapabilities {
  permissions: FinancePermission[];
}

export interface FinanceGuest {
  id: string;
  firstName: string;
  lastName: string;
  email: string | null;
}

export interface FinanceBooking {
  id: string;
  guestId: string;
  bookingCode: string;
  status: string;
  currency: string;
  checkIn: string;
  checkOut: string;
}

export interface LedgerEntry {
  id: string;
  propertyId: string;
  guestId: string;
  bookingId: string | null;
  entryType: string;
  side: 'debit' | 'credit';
  amount: string;
  currency: string;
  description: string;
  reason: string | null;
  occurredAt: string;
  reversalOfEntryId: string | null;
}

export interface GuestLedger {
  guestId: string;
  currency: string;
  debitTotal: string;
  creditTotal: string;
  balance: string;
  items: LedgerEntry[];
}

export interface GuestCharge {
  id: string;
  propertyId: string;
  guestId: string;
  bookingId: string | null;
  chargeCode: string;
  description: string;
  quantity: string;
  unitAmount: string;
  taxAmount: string;
  totalAmount: string;
  taxRateSnapshot: string;
  currency: string;
  occurredAt: string;
}

export interface FinancePayment {
  id: string;
  guestId: string;
  bookingId: string | null;
  invoiceId: string | null;
  provider: string;
  providerReference: string | null;
  amount: string;
  currency: string;
  status: string;
  paidAt: string | null;
}

export interface OnlineCheckout {
  paymentId: string;
  checkoutUrl: string;
  sessionId: string;
}

export interface FinanceRefund {
  id: string;
  paymentId: string;
  amount: string;
  currency: string;
  status: string;
  reason: string | null;
  refundedAt: string | null;
}

export interface FinanceInvoice {
  id: string;
  propertyId: string;
  guestId: string;
  bookingId: string | null;
  invoiceNumber: string;
  status: string;
  issuedAt: string | null;
  dueAt: string | null;
  currency: string;
  subtotal: string;
  taxTotal: string;
  total: string;
}

export interface FinanceInvoiceDetail extends FinanceInvoice {
  items: Array<{
    id: string;
    lineNumber: number;
    description: string;
    quantity: string;
    unitAmount: string;
    taxAmount: string;
    currency: string;
    entryType: string | null;
    isCredit: boolean;
  }>;
}

export interface FinanceExpenseCategory {
  id: string;
  code: string;
  name: string;
  isActive: boolean;
}

export interface FinanceExpense {
  id: string;
  propertyId: string;
  categoryId: string;
  description: string;
  amount: string;
  currency: string;
  expenseDate: string;
  vendorName: string | null;
  reference: string | null;
  status: string;
  reversalOfExpenseId: string | null;
}

export interface FinanceReportRow {
  currency: string;
  roomCharges: string;
  additionalServices: string;
  taxes: string;
  discounts: string;
  payments: string;
  refunds: string;
  adjustmentsDebit: string;
  adjustmentsCredit: string;
  receivableBalance: string;
  propertyExpenses: string;
}

@Injectable({ providedIn: 'root' })
export class FinanceService {
  private readonly apiClient = inject(ApiClientService);
  private readonly baseUrl = '/api/v1/company-admin/finance';

  capabilities(): Observable<FinanceCapabilities> {
    return this.apiClient.get(`${this.baseUrl}/capabilities`);
  }

  guests(propertyId: string): Observable<FinanceGuest[]> {
    return this.apiClient.get(
      `${this.baseUrl}/guests?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  bookings(propertyId: string): Observable<FinanceBooking[]> {
    return this.apiClient.get(
      `${this.baseUrl}/bookings?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  ledger(
    guestId: string,
    currency: string,
    propertyId: string,
    bookingId?: string,
  ): Observable<GuestLedger> {
    const bookingQuery = bookingId ? `&booking_id=${encodeURIComponent(bookingId)}` : '';
    return this.apiClient.get(
      `${this.baseUrl}/guests/${encodeURIComponent(guestId)}/ledger?currency=${encodeURIComponent(currency)}&property_id=${encodeURIComponent(propertyId)}${bookingQuery}`,
    );
  }

  addCharge(
    payload: {
      propertyId: string;
      guestId: string;
      bookingId: string | null;
      chargeCode: string;
      description: string;
      quantity: string;
      unitAmount: string;
    },
    idempotencyKey: string,
  ): Observable<GuestCharge> {
    return this.apiClient.post<typeof payload, GuestCharge>(`${this.baseUrl}/charges`, payload, {
      'Idempotency-Key': idempotencyKey,
    });
  }

  addDiscount(
    payload: {
      propertyId: string;
      guestId: string;
      bookingId: string | null;
      amount: string;
      currency: string;
      reason: string;
    },
    idempotencyKey: string,
  ): Observable<LedgerEntry[]> {
    return this.apiClient.post<typeof payload, LedgerEntry[]>(
      `${this.baseUrl}/discounts`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  addAdjustment(
    payload: {
      propertyId: string;
      guestId: string;
      bookingId: string | null;
      amount: string;
      currency: string;
      direction: 'debit' | 'credit';
      reason: string;
    },
    idempotencyKey: string,
  ): Observable<LedgerEntry> {
    return this.apiClient.post<typeof payload, LedgerEntry>(
      `${this.baseUrl}/adjustments`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  reverseLedgerEntry(entryId: string, reason: string): Observable<LedgerEntry> {
    return this.apiClient.post<{ reason: string }, LedgerEntry>(
      `${this.baseUrl}/ledger/${encodeURIComponent(entryId)}/reversals`,
      { reason },
    );
  }

  payments(propertyId: string): Observable<FinancePayment[]> {
    return this.apiClient.get(
      `${this.baseUrl}/payments?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  recordPayment(
    payload: {
      propertyId: string;
      guestId: string;
      bookingId: string | null;
      invoiceId: string | null;
      amount: string;
      currency: string;
      reference: string | null;
    },
    idempotencyKey: string,
  ): Observable<FinancePayment> {
    return this.apiClient.post<typeof payload, FinancePayment>(
      `${this.baseUrl}/payments`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  createOnlineCheckout(
    payload: {
      propertyId: string;
      guestId: string;
      bookingId: string | null;
      invoiceId: string | null;
      amount: string;
      currency: string;
    },
    idempotencyKey: string,
  ): Observable<OnlineCheckout> {
    return this.apiClient.post<typeof payload, OnlineCheckout>(
      `${this.baseUrl}/payments/checkout`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  refund(
    paymentId: string,
    payload: { amount: string; reason: string },
    idempotencyKey: string,
  ): Observable<FinanceRefund> {
    return this.apiClient.post<typeof payload, FinanceRefund>(
      `${this.baseUrl}/payments/${encodeURIComponent(paymentId)}/refunds`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  invoices(propertyId: string): Observable<FinanceInvoice[]> {
    return this.apiClient.get(
      `${this.baseUrl}/invoices?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  issueInvoice(payload: {
    propertyId: string;
    guestId: string;
    bookingId: string | null;
    currency: string;
    dueAt: string | null;
  }): Observable<FinanceInvoice> {
    return this.apiClient.post<typeof payload, FinanceInvoice>(`${this.baseUrl}/invoices`, payload);
  }

  invoice(invoiceId: string): Observable<FinanceInvoiceDetail> {
    return this.apiClient.get(`${this.baseUrl}/invoices/${encodeURIComponent(invoiceId)}`);
  }

  expenseCategories(): Observable<FinanceExpenseCategory[]> {
    return this.apiClient.get(`${this.baseUrl}/expense-categories`);
  }

  createExpenseCategory(payload: {
    code: string;
    name: string;
  }): Observable<FinanceExpenseCategory> {
    return this.apiClient.post<typeof payload, FinanceExpenseCategory>(
      `${this.baseUrl}/expense-categories`,
      payload,
    );
  }

  expenses(propertyId: string): Observable<FinanceExpense[]> {
    return this.apiClient.get(
      `${this.baseUrl}/expenses?property_id=${encodeURIComponent(propertyId)}`,
    );
  }

  createExpense(
    payload: {
      propertyId: string;
      categoryId: string;
      description: string;
      amount: string;
      currency: string;
      expenseDate: string;
      vendorName: string | null;
      reference: string | null;
    },
    idempotencyKey: string,
  ): Observable<FinanceExpense> {
    return this.apiClient.post<typeof payload, FinanceExpense>(
      `${this.baseUrl}/expenses`,
      payload,
      { 'Idempotency-Key': idempotencyKey },
    );
  }

  reverseExpense(expenseId: string, reason: string): Observable<FinanceExpense> {
    return this.apiClient.post<{ reason: string }, FinanceExpense>(
      `${this.baseUrl}/expenses/${encodeURIComponent(expenseId)}/reversals`,
      { reason },
    );
  }

  report(
    propertyId: string,
    fromDate: string,
    throughDate: string,
  ): Observable<{ rows: FinanceReportRow[] }> {
    const query = new URLSearchParams({
      property_id: propertyId,
      from_date: fromDate,
      through_date: throughDate,
    });
    return this.apiClient.get(`${this.baseUrl}/reports/summary?${query.toString()}`);
  }
}
