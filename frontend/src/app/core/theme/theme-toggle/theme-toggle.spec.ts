import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { ThemeToggle } from './theme-toggle';
import { ThemeService } from '../theme.service';
import { ThemePreference } from '../theme-preference';

describe('ThemeToggle', () => {
  const preference = signal<ThemePreference>('dark');
  const setPreference = vi.fn((v: ThemePreference) => preference.set(v));

  beforeEach(async () => {
    preference.set('dark');
    setPreference.mockClear();
    await TestBed.configureTestingModule({
      imports: [ThemeToggle],
      providers: [{ provide: ThemeService, useValue: { preference, setPreference } }],
    }).compileComponents();
  });

  async function render() {
    const fixture = TestBed.createComponent(ThemeToggle);
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  function buttons(el: HTMLElement) {
    return Array.from(el.querySelectorAll('button'));
  }

  it('REQ-FE-003: offers exactly Light, Dark and System in a labelled group', async () => {
    const el = await render();
    expect(el.querySelector('[role="radiogroup"][aria-label="Colour theme"]')).not.toBeNull();
    expect(buttons(el).map((b) => b.getAttribute('aria-label'))).toEqual([
      'Light',
      'Dark',
      'System',
    ]);
  });

  it('REQ-FE-003: marks the current option as selected', async () => {
    const el = await render();
    const pressed = buttons(el).filter((b) => b.getAttribute('aria-checked') === 'true');
    expect(pressed.map((b) => b.getAttribute('aria-label'))).toEqual(['Dark']);
  });

  it('REQ-FE-004: selecting an option calls ThemeService.setPreference', async () => {
    const el = await render();
    buttons(el)[0].click();
    expect(setPreference).toHaveBeenCalledWith('light');
  });
});
