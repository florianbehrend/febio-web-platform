/** The steps of a setup, in order (contracts/ui-screens.md). The ID is the route segment. */
export const SETUP_STEPS = [
  { id: 'geometry', label: 'Geometry' },
  { id: 'materials', label: 'Materials' },
  { id: 'loads', label: 'Loads' },
  { id: 'interactions', label: 'Interactions' },
  { id: 'mesh', label: 'Mesh' },
  { id: 'readiness', label: 'Readiness' },
] as const;

export type SetupStepId = (typeof SETUP_STEPS)[number]['id'];

export function isSetupStep(value: string | undefined): value is SetupStepId {
  return SETUP_STEPS.some((step) => step.id === value);
}
