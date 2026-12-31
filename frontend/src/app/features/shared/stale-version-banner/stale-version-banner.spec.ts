import { TestBed } from '@angular/core/testing';
import type { StaleVersion } from '../../../core/api/problem';
import { StaleVersionBanner } from './stale-version-banner';

const BY_BERT: StaleVersion = {
  current_version: 8,
  last_changed_by: 'Bert',
  last_changed_at: new Date(2026, 11, 3, 14, 2).toISOString(),
  last_changed_by_me: false,
  last_change_source: 'request',
  changes_since: 1,
};

describe('StaleVersionBanner', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 11, 3, 15, 0));
  });
  afterEach(() => vi.useRealTimers());

  function render(change: Partial<StaleVersion> = {}, item = 'setup') {
    const fixture = TestBed.createComponent(StaleVersionBanner);
    fixture.componentRef.setInput('item', item);
    fixture.componentRef.setInput('stale', { ...BY_BERT, ...change });
    document.body.append(fixture.nativeElement);
    fixture.detectChanges();
    const banner = fixture.nativeElement.querySelector('[role="alert"]') as HTMLElement;
    return { fixture, banner, text: banner.querySelector('p')!.textContent };
  }

  it('REQ-GR-075: names the other account and the time', () => {
    expect(render().text).toBe('Bert changed this setup at 14:02. Your change was not saved.');
    expect(render({}, 'material').text).toBe(
      'Bert changed this material at 14:02. Your change was not saved.',
    );
  });

  it('REQ-GR-075: adds the date when the change was not today', () => {
    const at = new Date(2026, 11, 2, 14, 2).toISOString();
    expect(render({ last_changed_at: at }).text).toBe(
      'Bert changed this setup on 2 Dec 2026 at 14:02. Your change was not saved.',
    );
  });

  it('REQ-GR-075: says that the uploaded geometry has been imported', () => {
    expect(render({ last_changed_by_me: true, last_change_source: 'processing' }).text).toBe(
      'The geometry you uploaded has been imported. Your change was not saved.',
    );
  });

  it('REQ-GR-075: names the other account when its upload was imported', () => {
    expect(render({ last_change_source: 'processing' }).text).toContain('Bert changed this setup');
  });

  it('REQ-GR-075: says that the user changed the item in another tab', () => {
    expect(render({ last_changed_by_me: true }).text).toBe(
      'You changed this setup in another tab or window at 14:02. Your change was not saved.',
    );
  });

  it('REQ-GR-075: names nobody when the account is not known', () => {
    expect(render({ last_changed_by: null }).text).toBe(
      'This setup was changed at 14:02. Your change was not saved.',
    );
  });

  it('REQ-GR-075: takes the focus when it appears', () => {
    const { banner } = render();
    expect(document.activeElement).toBe(banner);
  });

  it('REQ-GR-075: the reload action says that typed values are discarded', () => {
    const { fixture, banner } = render();
    const asked = vi.fn();
    fixture.componentInstance.discard.subscribe(asked);
    const button = banner.querySelector('button')!;
    expect(button.textContent?.trim()).toBe('Discard my changes and reload');
    button.click();
    expect(asked).toHaveBeenCalledOnce();
  });

  it('REQ-CH-074: "Show what changed" lists the entries since the held version', () => {
    const { fixture, banner } = render();
    const asked = vi.fn();
    fixture.componentInstance.showChanges.subscribe(asked);
    const button = [...banner.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Show what changed',
    );
    button!.click();
    expect(asked).toHaveBeenCalledOnce();
  });

  it('REQ-CH-074: the action is not offered for a material, which has no history yet', () => {
    expect(render({}, 'material').banner.textContent).not.toContain('Show what changed');
  });

  it('REQ-CH-074: the action is not offered when changes_since is 0', () => {
    expect(render({ changes_since: 0 }).banner.textContent).not.toContain('Show what changed');
  });
});
