import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { AdminNavigationComponent } from './admin-navigation.component';

describe('AdminNavigationComponent', () => {
  const auth = {
    logout: vi.fn().mockReturnValue(of({ message: 'Signed out' })),
  };

  beforeEach(() => {
    vi.clearAllMocks();
    auth.logout.mockReturnValue(of({ message: 'Signed out' }));
  });

  it('renders the workspace navigation links accessibly', async () => {
    await TestBed.configureTestingModule({
      imports: [AdminNavigationComponent],
      providers: [provideRouter([]), { provide: AuthService, useValue: auth }],
    }).compileComponents();

    const fixture = TestBed.createComponent(AdminNavigationComponent);
    fixture.componentRef.setInput('title', 'Company Admin');
    fixture.componentRef.setInput('items', [{ label: 'Dashboard', route: '/company' }]);
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('nav').getAttribute('aria-label')).toBe(
      'Company Admin navigation',
    );
    expect(fixture.nativeElement.textContent).toContain('Dashboard');
    expect(fixture.nativeElement.querySelector('.navigation-icon svg')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('button').textContent).toContain('Sign out');
  });

  it('signs out through the auth service and returns to login', async () => {
    await TestBed.configureTestingModule({
      imports: [AdminNavigationComponent],
      providers: [provideRouter([]), { provide: AuthService, useValue: auth }],
    }).compileComponents();
    const navigation = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    const fixture = TestBed.createComponent(AdminNavigationComponent);
    fixture.componentRef.setInput('title', 'Company Admin');
    fixture.componentRef.setInput('items', []);
    fixture.detectChanges();

    fixture.nativeElement.querySelector('button').click();

    expect(auth.logout).toHaveBeenCalledOnce();
    expect(navigation).toHaveBeenCalledWith('/login');
    expect(fixture.componentInstance.loggingOut()).toBe(false);
  });

  it('shows logout failures and allows retrying', async () => {
    auth.logout.mockReturnValue(throwError(() => new Error('Session closure failed')));
    await TestBed.configureTestingModule({
      imports: [AdminNavigationComponent],
      providers: [provideRouter([]), { provide: AuthService, useValue: auth }],
    }).compileComponents();
    const fixture = TestBed.createComponent(AdminNavigationComponent);
    fixture.componentRef.setInput('title', 'Company Admin');
    fixture.componentRef.setInput('items', []);
    fixture.detectChanges();

    fixture.nativeElement.querySelector('button').click();
    fixture.detectChanges();

    expect(fixture.componentInstance.logoutError()).toBe('Session closure failed');
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain(
      'Session closure failed',
    );
    expect(fixture.nativeElement.querySelector('button').disabled).toBe(false);
  });
});
