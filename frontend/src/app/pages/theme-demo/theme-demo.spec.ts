import { TestBed } from '@angular/core/testing';
import { ThemeDemo } from './theme-demo';

describe('ThemeDemo (temporary demo view)', () => {
  it('renders the shared building blocks: button, form field, card, chips and icons', async () => {
    await TestBed.configureTestingModule({ imports: [ThemeDemo] }).compileComponents();
    const fixture = TestBed.createComponent(ThemeDemo);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain('Design foundation');
    expect(el.querySelector('button[mat-flat-button]')).not.toBeNull();
    expect(el.querySelector('mat-form-field input')).not.toBeNull();
    expect(el.querySelectorAll('mat-card').length).toBeGreaterThan(0);
    expect(el.querySelectorAll('mat-chip').length).toBeGreaterThan(0);
    expect(el.querySelectorAll('mat-icon').length).toBeGreaterThan(0);
  });
});
