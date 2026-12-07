import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import type { ApiSchemas } from '../../../core/api/api-client';
import { SetupStore } from '../setup.store';
import { SETUP_STEPS } from '../steps';

type Finding = ApiSchemas['Finding'];

const STEP_LABELS: Record<string, string> = Object.fromEntries(
  SETUP_STEPS.map((step) => [step.id, step.label]),
);

/**
 * Step 6 of a setup: whether it is ready for simulation and, if not, what is missing
 * (contracts/ui-screens.md; REQ-SI-080 to REQ-SI-088). Every finding leads to the step
 * where it is fixed (REQ-SI-087). The report is part of the setup the store holds, so it
 * changes with every saved input (REQ-SI-086). One main action ends the flow: back to the
 * list when the setup is ready, otherwise to the first thing to fix (REQ-SI-101, REQ-SI-102).
 */
@Component({
  selector: 'app-readiness-step',
  imports: [RouterLink, MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './readiness-step.html',
  styleUrl: './readiness-step.scss',
})
export class ReadinessStep {
  protected readonly store = inject(SetupStore);

  protected readonly report = computed(() => this.store.setup()?.readiness ?? null);
  protected readonly groups = computed(() => {
    const findings = this.report()?.findings ?? [];
    return [
      {
        severity: 'blocking',
        title: 'To fix',
        icon: 'error',
        findings: findings.filter((f) => f.severity === 'blocking'),
      },
      {
        severity: 'warning',
        title: 'Worth a second look',
        icon: 'warning',
        findings: findings.filter((f) => f.severity === 'warning'),
      },
    ].filter((group) => group.findings.length > 0);
  });
  protected readonly toFix = computed(
    () => this.report()?.findings.filter((f) => f.severity === 'blocking').length ?? 0,
  );

  /** What the main action of a setup that is not ready leads to (REQ-SI-102). */
  protected readonly firstBlocking = computed(
    () => this.report()?.findings.find((f) => f.severity === 'blocking') ?? null,
  );

  protected stepLabel(finding: Finding): string {
    return STEP_LABELS[finding.step] ?? finding.step;
  }

  /** The link opens the step; this marks the part or contact it is about (REQ-SI-087). */
  protected opened(finding: Finding): void {
    if (finding.contact_id) {
      this.store.selectContact(finding.contact_id);
    } else if (finding.part_id) {
      this.store.select(finding.part_id);
    }
  }
}
