import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { ComponentFixture } from '@angular/core/testing';
import { MatSelectHarness } from '@angular/material/select/testing';

// Unit-test helpers for Material selects (`mat-select`). They drive the select as a user
// does: open it, click an option in its list. The list is rendered in the overlay, so the
// harness is looked up from the document root; this also finds selects inside dialogs.

let marks = 0;

/** The harness of the `mat-select` element. */
export async function selectHarness(
  fixture: ComponentFixture<unknown>,
  select: Element,
): Promise<MatSelectHarness> {
  if (!select.hasAttribute('data-test-select')) {
    marks += 1;
    select.setAttribute('data-test-select', String(marks));
  }
  const selector = `[data-test-select="${select.getAttribute('data-test-select')}"]`;
  return TestbedHarnessEnvironment.documentRootLoader(fixture).getHarness(
    MatSelectHarness.with({ selector }),
  );
}

/** Open the select and click the option with exactly this text. */
export async function chooseOption(
  fixture: ComponentFixture<unknown>,
  select: Element,
  text: string,
): Promise<void> {
  const harness = await selectHarness(fixture, select);
  await harness.open();
  await harness.clickOptions({ text });
}

/** The texts of the options the select offers. The list is closed again afterwards. */
export async function optionTexts(
  fixture: ComponentFixture<unknown>,
  select: Element,
): Promise<string[]> {
  const harness = await selectHarness(fixture, select);
  await harness.open();
  const texts = await Promise.all((await harness.getOptions()).map((option) => option.getText()));
  await harness.close();
  return texts;
}

/** The text the closed select shows: the chosen option, or its placeholder. */
export async function shownValue(
  fixture: ComponentFixture<unknown>,
  select: Element,
): Promise<string> {
  return (await selectHarness(fixture, select)).getValueText();
}
