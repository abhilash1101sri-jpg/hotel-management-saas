import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { forkJoin, Observable } from 'rxjs';

import {
  CompanyAdministrationService,
  Property,
} from '../../core/tenant/company-administration.service';
import {
  FinanceBooking,
  FinanceCapabilities,
  FinanceExpense,
  FinanceExpenseCategory,
  FinanceGuest,
  FinanceInvoice,
  FinanceInvoiceDetail,
  FinancePayment,
  FinancePermission,
  FinanceReportRow,
  FinanceService,
  GuestLedger,
  LedgerEntry,
} from '../../core/tenant/finance.service';

type FinanceTab = 'ledger' | 'payments' | 'invoices' | 'expenses' | 'reports';

const MONEY_PATTERN = /^\d{1,10}(?:\.\d{1,2})?$/;

@Component({
  selector: 'app-finance-page',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './finance.page.html',
  styleUrl: './finance.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FinancePage implements OnInit {
  private readonly administration = inject(CompanyAdministrationService);
  private readonly api = inject(FinanceService);

  readonly properties = signal<Property[]>([]);
  readonly propertyId = signal('');
  readonly permissions = signal<FinanceCapabilities['permissions']>([]);
  readonly activeTab = signal<FinanceTab>('ledger');
  readonly guests = signal<FinanceGuest[]>([]);
  readonly bookings = signal<FinanceBooking[]>([]);
  readonly selectedGuestId = signal('');
  readonly selectedBookingId = signal('');
  readonly ledger = signal<GuestLedger | null>(null);
  readonly payments = signal<FinancePayment[]>([]);
  readonly selectedPaymentId = signal('');
  readonly invoices = signal<FinanceInvoice[]>([]);
  readonly invoiceDetail = signal<FinanceInvoiceDetail | null>(null);
  readonly expenseCategories = signal<FinanceExpenseCategory[]>([]);
  readonly expenses = signal<FinanceExpense[]>([]);
  readonly reportRows = signal<FinanceReportRow[]>([]);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly reportLoading = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly successMessage = signal<string | null>(null);

  private readonly pendingKeys = new Map<string, { fingerprint: string; key: string }>();

  readonly chargeForm = new FormGroup({
    chargeCode: new FormControl('service', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(80)],
    }),
    description: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(500)],
    }),
    quantity: new FormControl('1', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^\d{1,7}(?:\.\d{1,3})?$/)],
    }),
    unitAmount: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(MONEY_PATTERN)],
    }),
  });
  readonly discountForm = this.amountReasonForm();
  readonly adjustmentForm = new FormGroup({
    amount: this.moneyControl(),
    direction: new FormControl<'debit' | 'credit'>('debit', { nonNullable: true }),
    reason: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(3), Validators.maxLength(1000)],
    }),
  });
  readonly reverseLedgerForm = new FormGroup({
    entryId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    reason: this.reasonControl(),
  });
  readonly paymentForm = new FormGroup({
    amount: this.moneyControl(),
    reference: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(255)] }),
    invoiceId: new FormControl('', { nonNullable: true }),
  });
  readonly refundForm = new FormGroup({
    amount: this.moneyControl(),
    reason: this.reasonControl(),
  });
  readonly invoiceForm = new FormGroup({
    dueAt: new FormControl('', { nonNullable: true }),
  });
  readonly categoryForm = new FormGroup({
    code: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(80)],
    }),
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(200)],
    }),
  });
  readonly expenseForm = new FormGroup({
    categoryId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    description: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(1000)],
    }),
    amount: this.moneyControl(),
    expenseDate: new FormControl(this.localDate(), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    vendorName: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(500)] }),
    reference: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(255)] }),
  });
  readonly reverseExpenseForm = new FormGroup({
    expenseId: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    reason: this.reasonControl(),
  });
  readonly reportForm = new FormGroup({
    fromDate: new FormControl(this.localDate(), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    throughDate: new FormControl(this.localDate(), {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });

  ngOnInit(): void {
    this.api.capabilities().subscribe({
      next: ({ permissions }) => {
        this.permissions.set(permissions);
        if (!permissions.includes('finance.read')) {
          this.loading.set(false);
          return;
        }
        this.administration.listProperties().subscribe({
          next: (properties) => {
            this.properties.set(properties);
            const selected =
              properties.find((property) => property.status === 'active') ?? properties[0];
            if (selected) {
              this.selectProperty(selected.id);
            } else {
              this.loading.set(false);
            }
          },
          error: (error: unknown) => this.fail(error),
        });
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  hasPermission(permission: FinancePermission): boolean {
    return this.permissions().includes(permission);
  }

  hasAnyPermission(...permissions: FinancePermission[]): boolean {
    return permissions.some((permission) => this.hasPermission(permission));
  }

  canManageGuestLedger(): boolean {
    return this.hasPermission('finance.manage');
  }

  selectProperty(id: string): void {
    this.propertyId.set(id);
    this.selectedBookingId.set('');
    this.errorMessage.set(null);
    this.successMessage.set(null);
    this.ledger.set(null);
    this.invoiceDetail.set(null);
    this.reportRows.set([]);
    if (!id) {
      this.loading.set(false);
      return;
    }
    this.loading.set(true);
    forkJoin({
      guests: this.api.guests(id),
      bookings: this.api.bookings(id),
      payments: this.api.payments(id),
      invoices: this.api.invoices(id),
      categories: this.api.expenseCategories(),
      expenses: this.api.expenses(id),
    }).subscribe({
      next: (result) => {
        this.guests.set(result.guests);
        this.bookings.set(result.bookings);
        this.payments.set(result.payments);
        this.invoices.set(result.invoices);
        this.expenseCategories.set(result.categories);
        this.expenses.set(result.expenses);
        this.loading.set(false);
        const selectedGuest =
          result.guests.find((guest) => guest.id === this.selectedGuestId()) ?? result.guests[0];
        this.selectedGuestId.set(selectedGuest?.id ?? '');
        this.loadLedger();
        this.updateSelectedPayment();
      },
      error: (error: unknown) => this.fail(error),
    });
  }

  onPropertyChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.selectProperty(event.target.value);
    }
  }

  onGuestChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.selectedGuestId.set(event.target.value);
      this.selectedBookingId.set('');
      this.loadLedger();
    }
  }

  onBookingChange(event: Event): void {
    if (!(event.target instanceof HTMLSelectElement)) {
      return;
    }
    const bookingId = event.target.value;
    this.selectedBookingId.set(bookingId);
    const booking = this.bookings().find((item) => item.id === bookingId);
    if (booking) {
      this.selectedGuestId.set(booking.guestId);
      this.loadLedger();
    }
  }

  bookingsForSelectedGuest(): FinanceBooking[] {
    return this.bookings().filter((booking) => booking.guestId === this.selectedGuestId());
  }

  selectTab(tab: FinanceTab): void {
    this.activeTab.set(tab);
  }

  loadLedger(): void {
    const property = this.selectedProperty();
    const guestId = this.selectedGuestId();
    if (!property || !guestId || !this.hasPermission('finance.read')) {
      this.ledger.set(null);
      return;
    }
    this.api
      .ledger(guestId, property.currency, property.id, this.selectedBookingId() || undefined)
      .subscribe({
        next: (ledger) => this.ledger.set(ledger),
        error: (error: unknown) => this.fail(error),
      });
  }

  addCharge(): void {
    if (!this.chargeForm.valid || !this.selectedGuestId() || !this.propertyId() || this.saving()) {
      this.chargeForm.markAllAsTouched();
      return;
    }
    const value = this.chargeForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      chargeCode: value.chargeCode.trim(),
      description: value.description.trim(),
      quantity: value.quantity,
      unitAmount: value.unitAmount,
    };
    this.submit(
      this.api.addCharge(payload, this.keyFor('charge', payload)),
      'Guest charge posted with server-calculated tax.',
      () => {
        this.chargeForm.reset({
          chargeCode: 'service',
          description: '',
          quantity: '1',
          unitAmount: '',
        });
        this.loadLedger();
      },
      'charge',
    );
  }

  addDiscount(): void {
    if (
      !this.discountForm.valid ||
      !this.selectedGuestId() ||
      !this.propertyId() ||
      this.saving()
    ) {
      this.discountForm.markAllAsTouched();
      return;
    }
    const value = this.discountForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      amount: value.amount,
      currency: this.selectedProperty()?.currency ?? '',
      reason: value.reason.trim(),
    };
    this.submit(
      this.api.addDiscount(payload, this.keyFor('discount', payload)),
      'Discount and applicable tax credit posted.',
      () => {
        this.discountForm.reset({ amount: '', reason: '' });
        this.loadLedger();
      },
      'discount',
    );
  }

  addAdjustment(): void {
    if (
      !this.adjustmentForm.valid ||
      !this.selectedGuestId() ||
      !this.propertyId() ||
      this.saving()
    ) {
      this.adjustmentForm.markAllAsTouched();
      return;
    }
    const value = this.adjustmentForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      amount: value.amount,
      currency: this.selectedProperty()?.currency ?? '',
      direction: value.direction,
      reason: value.reason.trim(),
    };
    this.submit(
      this.api.addAdjustment(payload, this.keyFor('adjustment', payload)),
      'Ledger adjustment posted.',
      () => {
        this.adjustmentForm.reset({ amount: '', direction: 'debit', reason: '' });
        this.loadLedger();
      },
      'adjustment',
    );
  }

  reverseLedgerEntry(): void {
    if (!this.reverseLedgerForm.valid || this.saving()) {
      this.reverseLedgerForm.markAllAsTouched();
      return;
    }
    const { entryId, reason } = this.reverseLedgerForm.getRawValue();
    this.submit(
      this.api.reverseLedgerEntry(entryId, reason.trim()),
      'Reversal entry posted to the ledger.',
      () => {
        this.reverseLedgerForm.reset({ entryId: '', reason: '' });
        this.loadLedger();
      },
    );
  }

  recordPayment(): void {
    if (!this.paymentForm.valid || !this.selectedGuestId() || !this.propertyId() || this.saving()) {
      this.paymentForm.markAllAsTouched();
      return;
    }
    const value = this.paymentForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      invoiceId: value.invoiceId || null,
      amount: value.amount,
      currency: this.selectedProperty()?.currency ?? '',
      reference: value.reference.trim() || null,
    };
    this.submit(
      this.api.recordPayment(payload, this.keyFor('payment', payload)),
      'Payment recorded.',
      (payment) => {
        this.payments.update((items) => [
          payment,
          ...items.filter((item) => item.id !== payment.id),
        ]);
        this.selectedPaymentId.set(payment.id);
        this.paymentForm.reset({ amount: '', reference: '', invoiceId: '' });
        this.loadLedger();
      },
      'payment',
    );
  }

  startOnlineCheckout(): void {
    if (!this.paymentForm.valid || !this.selectedGuestId() || !this.propertyId() || this.saving()) {
      this.paymentForm.markAllAsTouched();
      return;
    }
    const value = this.paymentForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      invoiceId: value.invoiceId || null,
      amount: value.amount,
      currency: this.selectedProperty()?.currency ?? '',
    };
    this.api.createOnlineCheckout(payload, this.keyFor('online-checkout', payload)).subscribe({
      next: (checkout) => window.location.assign(checkout.checkoutUrl),
      error: (error: unknown) => this.fail(error),
    });
  }

  refundPayment(): void {
    if (!this.refundForm.valid || !this.selectedPaymentId() || this.saving()) {
      this.refundForm.markAllAsTouched();
      return;
    }
    const value = this.refundForm.getRawValue();
    const payload = { amount: value.amount, reason: value.reason.trim() };
    this.submit(
      this.api.refund(
        this.selectedPaymentId(),
        payload,
        this.keyFor('refund', { paymentId: this.selectedPaymentId(), ...payload }),
      ),
      'Refund recorded as a ledger debit.',
      () => {
        this.refundForm.reset({ amount: '', reason: '' });
        this.selectProperty(this.propertyId());
      },
      'refund',
    );
  }

  issueInvoice(): void {
    if (!this.selectedGuestId() || !this.propertyId() || this.saving()) {
      return;
    }
    const payload = {
      propertyId: this.propertyId(),
      guestId: this.selectedGuestId(),
      bookingId: this.selectedBookingId() || null,
      currency: this.selectedProperty()?.currency ?? '',
      dueAt: this.invoiceForm.controls.dueAt.value
        ? new Date(`${this.invoiceForm.controls.dueAt.value}T23:59:59`).toISOString()
        : null,
    };
    this.submit(
      this.api.issueInvoice(payload),
      'Invoice issued from uninvoiced guest-ledger entries.',
      (invoice) => {
        this.invoices.update((items) => [invoice, ...items]);
        this.invoiceForm.reset({ dueAt: '' });
      },
    );
  }

  showInvoice(invoiceId: string): void {
    this.invoiceDetail.set(null);
    this.api.invoice(invoiceId).subscribe({
      next: (invoice) => this.invoiceDetail.set(invoice),
      error: (error: unknown) => this.fail(error),
    });
  }

  createCategory(): void {
    if (!this.categoryForm.valid || this.saving()) {
      this.categoryForm.markAllAsTouched();
      return;
    }
    const value = this.categoryForm.getRawValue();
    this.submit(
      this.api.createExpenseCategory({ code: value.code.trim(), name: value.name.trim() }),
      'Expense category created.',
      (category) => {
        this.expenseCategories.update((items) => [...items, category]);
        this.categoryForm.reset({ code: '', name: '' });
      },
    );
  }

  createExpense(): void {
    if (!this.expenseForm.valid || !this.propertyId() || this.saving()) {
      this.expenseForm.markAllAsTouched();
      return;
    }
    const value = this.expenseForm.getRawValue();
    const payload = {
      propertyId: this.propertyId(),
      categoryId: value.categoryId,
      description: value.description.trim(),
      amount: value.amount,
      currency: this.selectedProperty()?.currency ?? '',
      expenseDate: value.expenseDate,
      vendorName: value.vendorName.trim() || null,
      reference: value.reference.trim() || null,
    };
    this.submit(
      this.api.createExpense(payload, this.keyFor('expense', payload)),
      'Property expense posted.',
      (expense) => {
        this.expenses.update((items) => [expense, ...items]);
        this.expenseForm.reset({
          categoryId: '',
          description: '',
          amount: '',
          expenseDate: this.localDate(),
          vendorName: '',
          reference: '',
        });
      },
      'expense',
    );
  }

  reverseExpense(): void {
    if (!this.reverseExpenseForm.valid || this.saving()) {
      this.reverseExpenseForm.markAllAsTouched();
      return;
    }
    const value = this.reverseExpenseForm.getRawValue();
    this.submit(
      this.api.reverseExpense(value.expenseId, value.reason.trim()),
      'Expense reversal posted.',
      (expense) => {
        this.expenses.update((items) => [expense, ...items]);
        this.reverseExpenseForm.reset({ expenseId: '', reason: '' });
      },
    );
  }

  loadReport(): void {
    if (this.reportForm.invalid || !this.propertyId()) {
      this.reportForm.markAllAsTouched();
      return;
    }
    const { fromDate, throughDate } = this.reportForm.getRawValue();
    if (throughDate < fromDate) {
      this.errorMessage.set('The end date must be on or after the start date.');
      return;
    }
    this.reportLoading.set(true);
    this.errorMessage.set(null);
    this.api.report(this.propertyId(), fromDate, throughDate).subscribe({
      next: ({ rows }) => {
        this.reportRows.set(rows);
        this.reportLoading.set(false);
      },
      error: (error: unknown) => {
        this.reportLoading.set(false);
        this.fail(error);
      },
    });
  }

  selectedProperty(): Property | undefined {
    return this.properties().find((property) => property.id === this.propertyId());
  }

  guestName(guestId: string): string {
    const guest = this.guests().find((item) => item.id === guestId);
    return guest ? `${guest.firstName} ${guest.lastName}` : 'Guest';
  }

  invoiceNumber(invoiceId: string | null): string {
    return this.invoices().find((item) => item.id === invoiceId)?.invoiceNumber ?? 'Unallocated';
  }

  categoryName(categoryId: string): string {
    return this.expenseCategories().find((item) => item.id === categoryId)?.name ?? 'Category';
  }

  canReverseEntry(entry: LedgerEntry): boolean {
    const alreadyReversed = this.ledger()?.items.some(
      (item) => item.reversalOfEntryId === entry.id,
    );
    return (
      this.canManageGuestLedger() &&
      entry.entryType !== 'payment' &&
      entry.entryType !== 'payment_refund' &&
      !entry.reversalOfEntryId &&
      !alreadyReversed
    );
  }

  onPaymentChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.selectedPaymentId.set(event.target.value);
    }
  }

  onInvoicePaymentChange(event: Event): void {
    if (event.target instanceof HTMLSelectElement) {
      this.paymentForm.controls.invoiceId.setValue(event.target.value);
    }
  }

  private updateSelectedPayment(): void {
    if (!this.payments().some((payment) => payment.id === this.selectedPaymentId())) {
      this.selectedPaymentId.set(this.payments()[0]?.id ?? '');
    }
  }

  private submit<T>(
    request: Observable<T>,
    message: string,
    onSuccess?: (result: T) => void,
    operation?: string,
  ): void {
    this.saving.set(true);
    this.errorMessage.set(null);
    request.subscribe({
      next: (result) => {
        if (operation) {
          this.pendingKeys.delete(operation);
        }
        this.successMessage.set(message);
        this.saving.set(false);
        onSuccess?.(result);
      },
      error: (error: unknown) => {
        this.fail(error);
        this.saving.set(false);
      },
    });
  }

  private keyFor(operation: string, payload: object): string {
    const fingerprint = JSON.stringify(payload);
    const pending = this.pendingKeys.get(operation);
    if (pending?.fingerprint === fingerprint) {
      return pending.key;
    }
    const key = crypto.randomUUID();
    this.pendingKeys.set(operation, { fingerprint, key });
    return key;
  }

  private fail(error: unknown): void {
    this.errorMessage.set(this.describeError(error));
    this.loading.set(false);
  }

  private describeError(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const body: unknown = error.error;
      if (typeof body === 'object' && body !== null && 'detail' in body) {
        const detail = body.detail;
        if (typeof detail === 'string') {
          return detail;
        }
      }
      return error.message || 'The request could not be completed.';
    }
    return 'The request could not be completed.';
  }

  private amountReasonForm(): FormGroup<{
    amount: FormControl<string>;
    reason: FormControl<string>;
  }> {
    return new FormGroup({ amount: this.moneyControl(), reason: this.reasonControl() });
  }

  private moneyControl(): FormControl<string> {
    return new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(MONEY_PATTERN)],
    });
  }

  private reasonControl(): FormControl<string> {
    return new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(3), Validators.maxLength(1000)],
    });
  }

  private localDate(): string {
    const now = new Date();
    const localDate = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
    return localDate.toISOString().slice(0, 10);
  }
}
