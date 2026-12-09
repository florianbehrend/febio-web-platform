import { TestBed } from '@angular/core/testing';
import { OwnerLabel } from './owner-label';

describe('OwnerLabel', () => {
  function render(ownerDisplayName: string | null, predefined = false): HTMLElement {
    const fixture = TestBed.createComponent(OwnerLabel);
    fixture.componentRef.setInput('ownerDisplayName', ownerDisplayName);
    fixture.componentRef.setInput('predefined', predefined);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it("REQ-OW-013: shows the owner's display name", () => {
    expect(render('Anna Example').textContent?.trim()).toBe('Anna Example');
  });

  it('REQ-OW-013: says "no owner" for an item without an owner', () => {
    expect(render(null).textContent?.trim()).toBe('no owner');
  });

  it('REQ-OW-030: shows nothing for a predefined material, which keeps its own label', () => {
    expect(render(null, true).textContent?.trim()).toBe('');
  });
});
