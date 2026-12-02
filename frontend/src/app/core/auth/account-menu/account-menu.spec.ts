import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { Router, provideRouter } from '@angular/router';
import { AuthService } from '../auth.service';
import type { AccountView } from '../auth.service';
import { AccountMenu } from './account-menu';

const ACCOUNT: AccountView = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };

describe('AccountMenu', () => {
  const account = signal<AccountView | null>(ACCOUNT);
  const signOut = vi.fn<() => Promise<void>>();

  beforeEach(async () => {
    account.set(ACCOUNT);
    signOut.mockReset().mockResolvedValue(undefined);
    await TestBed.configureTestingModule({
      imports: [AccountMenu],
      providers: [provideRouter([]), { provide: AuthService, useValue: { account, signOut } }],
    }).compileComponents();
  });

  async function render() {
    const fixture = TestBed.createComponent(AccountMenu);
    await fixture.whenStable();
    return fixture;
  }

  function trigger(el: HTMLElement) {
    return el.querySelector('button[aria-haspopup="menu"]') as HTMLButtonElement | null;
  }

  async function openMenu() {
    const fixture = await render();
    trigger(fixture.nativeElement)!.click();
    await fixture.whenStable();
    const items = Array.from(document.querySelectorAll<HTMLElement>('[role="menuitem"]'));
    return { fixture, items };
  }

  it('REQ-AU-033: shows the display name as menu trigger', async () => {
    const fixture = await render();
    expect(trigger(fixture.nativeElement)?.textContent).toContain('Anna Example');
  });

  it('REQ-AU-033: the menu offers "Change password" and "Sign out"', async () => {
    const { items } = await openMenu();
    expect(items.map((item) => item.textContent?.trim())).toEqual([
      expect.stringContaining('Change password'),
      expect.stringContaining('Sign out'),
    ]);
    expect(items[0].getAttribute('href')).toBe('/account/password');
  });

  it('REQ-AU-034: "Sign out" navigates to /sign-in', async () => {
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    const { fixture, items } = await openMenu();
    items[1].click();
    await fixture.whenStable();
    expect(signOut).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith('/sign-in');
  });

  it('REQ-AU-033: nothing is shown while signed out', async () => {
    account.set(null);
    const fixture = await render();
    expect(trigger(fixture.nativeElement)).toBeNull();
    expect((fixture.nativeElement as HTMLElement).textContent?.trim()).toBe('');
  });
});
