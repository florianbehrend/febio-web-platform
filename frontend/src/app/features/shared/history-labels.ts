import type { ApiSchemas } from '../../core/api/api-client';
import { DENSITY_UNIT, MODEL_LABELS, PARAMETER_FIELDS } from '../materials/material-format';
import { Vector, describeVector, formatNumber, listed } from './vector-text';

export type HistoryEntry = ApiSchemas['HistoryEntryView'];
export type HistoryChange = ApiSchemas['HistoryChange'];
type HistoryValue = HistoryChange['old'];

/** One line of an entry: "<label>: <old> → <new>", or a sentence that needs no two values. */
export type ChangeLine = { label: string; old: string; new: string } | { text: string };

/** What an input is called, and where the values are not shown as they are, how they read. */
type Label = (change: HistoryChange) => ChangeLine;

function isVector(value: HistoryValue): value is Vector & Record<string, number> {
  return typeof value === 'object' && value !== null && 'x' in value && 'y' in value;
}

/** A value with its unit, as the input screens write it; "not set" for none (REQ-CH-002). */
function valueText(value: HistoryValue, unit: string | null): string {
  if (value === null) {
    return 'not set';
  }
  if (Array.isArray(value)) {
    return value.length ? listed(value) : 'none';
  }
  if (isVector(value)) {
    return describeVector(value, unit ?? '').trim();
  }
  if (typeof value === 'object') {
    return JSON.stringify(value);
  }
  const text = typeof value === 'number' ? formatNumber(value) : String(value);
  return unit ? `${text} ${unit}` : text;
}

function values(label: string, change: HistoryChange): ChangeLine {
  return {
    label,
    old: valueText(change.old, change.unit),
    new: valueText(change.new, change.unit),
  };
}

const contactOf = ({ subject }: HistoryChange) =>
  `between ${subject['part_a']} and ${subject['part_b']}`;

function counted(count: number, one: string): string {
  return `${count} ${one}${count === 1 ? '' : 's'}`;
}

/** What a finished import removed with the old parts; one line for all of them (REQ-CH-014). */
const REMOVED_INPUTS: Record<string, string> = {
  'geometry.removed_assignments': 'material assignment',
  'geometry.removed_fixations': 'fixation',
  'geometry.removed_movements': 'movement',
  'geometry.removed_forces': 'force',
  'geometry.removed_contacts': 'contact',
};

function pendingFile({ old, new: uploaded }: HistoryChange): ChangeLine {
  if (uploaded === null) {
    return { text: `Failed upload removed: ${old}` };
  }
  return {
    text:
      `Geometry file uploaded: ${uploaded}` +
      (old === null ? '' : ` (instead of the failed upload ${old})`),
  };
}

const PARAMETER_LABELS = new Map<string, string>(
  Object.values(PARAMETER_FIELDS)
    .flat()
    .map((field) => [field.key, field.label]),
);

/** A material model by its name on the input screen; an unknown one as its code. */
function modelName(value: HistoryValue): HistoryValue {
  const names: Record<string, string> = MODEL_LABELS;
  return typeof value === 'string' && Object.hasOwn(names, value) ? names[value] : value;
}

/**
 * The words of the input screens for each field code of a setup or material
 * (specs/014-change-history/data-model.md, "Field codes"). A feature that adds an input to the
 * version of a setup or material adds its code here (REQ-CH-010, REQ-CH-011).
 */
const LABELS: Record<string, Label> = {
  'setup.name': (change) => values('Name', change),
  'setup.source': (change) => ({ text: `Duplicated from ${change.new}` }),
  'geometry.pending_file': pendingFile,
  'geometry.file': (change) => values('Geometry', change),
  'geometry.parts': (change) => ({
    text: `${counted(Number(change.new), 'part')} (before: ${change.old})`,
  }),
  'geometry.import_failed': ({ subject }) => ({ text: `Reading ${subject['file']} failed` }),
  'part.name': (change) => values('Part name', change),
  'part.mesh_size': (change) => values(`Maximum mesh size of ${change.subject['part']}`, change),
  'part.material': (change) => values(`Material of ${change.subject['part']}`, change),
  'part.material_values': ({ subject }) => ({
    text: `Material ${subject['material']} of ${subject['part']} updated to the current library values`,
  }),
  'part.fixation': (change) => values(`Fixed directions of ${change.subject['part']}`, change),
  'part.movement': (change) => values(`Movement of ${change.subject['part']}`, change),
  'part.force': (change) => values(`Force on ${change.subject['part']}`, change),
  contact: (change) => ({
    text: `Contact ${contactOf(change)} ${change.new === null ? 'deleted' : 'added'}`,
  }),
  'contact.friction': (change) => values(`Coefficient of friction ${contactOf(change)}`, change),
  'material.name': (change) => values('Name', change),
  'material.source': (change) => ({ text: `Copied from ${change.new}` }),
  'material.model': (change) =>
    values('Model', { ...change, old: modelName(change.old), new: modelName(change.new) }),
  // The entry has the unit as a code; the screens write it with a superscript.
  'material.density': (change) => values('Density', { ...change, unit: DENSITY_UNIT }),
  'material.parameter': (change) => {
    const parameter = change.subject['parameter'];
    return values(PARAMETER_LABELS.get(parameter) ?? parameter, change);
  },
  'material.hardness': (change) => values('Estimated from hardness', change),
  owner: (change) => values('Owner', change),
  sharing: (change) => ({
    text: `${change.new === null ? 'No longer shared' : 'Shared'} with ${change.subject['group']}`,
  }),
};

/** An unknown code, for example of a newer backend, is shown as it is (research R13). */
function changeLine(change: HistoryChange): ChangeLine {
  const label = Object.hasOwn(LABELS, change.field) ? LABELS[change.field] : null;
  return label ? label(change) : values(change.field, change);
}

/** The lines of an entry (REQ-CH-071). */
export function entryLines(entry: Pick<HistoryEntry, 'kind' | 'changes'>): ChangeLine[] {
  if (entry.kind === 'created') {
    return [{ text: 'Created' }];
  }
  if (entry.kind === 'baseline') {
    return [{ text: 'History starts here' }];
  }
  const isRemoval = (change: HistoryChange) => Object.hasOwn(REMOVED_INPUTS, change.field);
  const lines = entry.changes.filter((change) => !isRemoval(change)).map(changeLine);
  const removed = entry.changes
    .filter(isRemoval)
    .map((change) => counted(Number(change.old), REMOVED_INPUTS[change.field]));
  return removed.length ? [...lines, { text: `Removed: ${removed.join(', ')}` }] : lines;
}

/** Who made an entry that is not a change by the named account itself (REQ-CH-071). */
export function entryMark(source: HistoryEntry['source']): string | null {
  switch (source) {
    case 'processing':
      return 'by processing';
    case 'administrator':
      return 'by an administrator';
    default:
      return null;
  }
}
