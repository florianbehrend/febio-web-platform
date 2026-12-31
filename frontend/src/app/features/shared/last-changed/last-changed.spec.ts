import { TestBed } from '@angular/core/testing';
import { LastChanged } from './last-changed';

describe('LastChanged', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 11, 3, 15, 0));
  });
  afterEach(() => vi.useRealTimers());

  function text(by: string | null, at: Date): string {
    const fixture = TestBed.createComponent(LastChanged);
    fixture.componentRef.setInput('by', by);
    fixture.componentRef.setInput('at', at.toISOString());
    fixture.detectChanges();
    return (fixture.nativeElement as HTMLElement).textContent!.replace(/\s+/g, ' ').trim();
  }

  it('REQ-GR-074: names the account and the time of a change of today', () => {
    expect(text('Bert', new Date(2026, 11, 3, 14, 2))).toBe('Last changed by Bert, 14:02');
  });

  it('REQ-GR-074: adds the date when the change was not today', () => {
    expect(text('Bert', new Date(2026, 11, 2, 14, 2))).toBe(
      'Last changed by Bert, 2 Dec 2026, 14:02',
    );
  });

  it('REQ-GR-074: says "unknown" when the account is not known', () => {
    expect(text(null, new Date(2026, 11, 3, 14, 2))).toBe('Last changed: unknown');
  });

  it('REQ-CH-070: the line opens the history where the item has one', () => {
    const fixture = TestBed.createComponent(LastChanged);
    fixture.componentRef.setInput('by', 'Bert');
    fixture.componentRef.setInput('at', new Date(2026, 11, 3, 14, 2).toISOString());
    fixture.detectChanges();
    const button = () => (fixture.nativeElement as HTMLElement).querySelector('button');
    expect(button()).toBeNull();

    fixture.componentRef.setInput('link', true);
    fixture.detectChanges();
    const asked = vi.fn();
    fixture.componentInstance.history.subscribe(asked);
    expect(button()!.textContent).toContain('Last changed by Bert');
    button()!.click();
    expect(asked).toHaveBeenCalledOnce();
  });
});
