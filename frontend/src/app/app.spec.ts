import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { AuthService } from './core/auth/auth.service';
import type { AccountView } from './core/auth/auth.service';

describe('App shell', () => {
  it('renders the app title, the theme control (REQ-FE-003) and the router outlet', async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.app-title')?.textContent).toContain('FEBio Web Platform');
    expect(el.querySelector('app-theme-toggle')).not.toBeNull();
    expect(el.querySelector('router-outlet')).not.toBeNull();
    expect(el.querySelector('.app-nav')).toBeNull(); // signed out
  });

  describe('main navigation (spec 013)', () => {
    const account = signal<AccountView | null>(null);
    const isAdministrator = signal(false);
    const mustChangePassword = signal(false);
    const roleTakenBack = signal(false);
    const dismissRoleTakenBack = vi.fn(() => roleTakenBack.set(false));

    async function render() {
      await TestBed.configureTestingModule({
        imports: [App],
        providers: [
          provideRouter([]),
          {
            provide: AuthService,
            useValue: {
              account,
              isAdministrator,
              mustChangePassword,
              roleTakenBack,
              dismissRoleTakenBack,
            },
          },
        ],
      }).compileComponents();
      const fixture = TestBed.createComponent(App);
      await fixture.whenStable();
      return fixture;
    }

    function links(el: HTMLElement): [string, string | null][] {
      return [...el.querySelectorAll('.app-nav a')].map((a) => [
        a.textContent?.trim() ?? '',
        a.getAttribute('href'),
      ]);
    }

    beforeEach(() => {
      account.set({ sign_in_name: 'carla@example.com', display_name: 'Carla Example' });
      isAdministrator.set(false);
      mustChangePassword.set(false);
      roleTakenBack.set(false);
    });

    it('REQ-AD-080: "Administration" is offered only while the user is an administrator', async () => {
      const fixture = await render();
      const el = fixture.nativeElement as HTMLElement;
      expect(links(el)).toEqual([
        ['Setups', '/setups'],
        ['Materials', '/materials'],
        ['Groups', '/groups'], // REQ-GR-077
      ]);

      isAdministrator.set(true);
      await fixture.whenStable();
      expect(links(el)[3]).toEqual(['Administration', '/administration']);

      isAdministrator.set(false);
      await fixture.whenStable();
      expect(links(el).length).toBe(3);
    });

    it('REQ-AD-085: a user who must change the password gets the account menu but no navigation', async () => {
      isAdministrator.set(true);
      mustChangePassword.set(true);
      const fixture = await render();
      const el = fixture.nativeElement as HTMLElement;
      expect(el.querySelector('.app-nav')).toBeNull();
      // The sign-out control stays: it is in the account menu.
      expect(el.querySelector('app-account-menu button')?.textContent).toContain('Carla Example');
    });

    it('REQ-AD-088: a taken-back role is said until the user dismisses the note', async () => {
      const fixture = await render();
      const el = fixture.nativeElement as HTMLElement;
      const note = () => el.querySelector('[role="alert"]')?.textContent?.trim() ?? '';
      expect(note()).toBe('');

      roleTakenBack.set(true);
      await fixture.whenStable();
      expect(note()).toContain('Your administrator role was taken back.');

      (el.querySelector('[role="alert"] button') as HTMLButtonElement).click();
      await fixture.whenStable();
      expect(dismissRoleTakenBack).toHaveBeenCalledOnce();
      expect(note()).toBe('');
    });
  });
});
