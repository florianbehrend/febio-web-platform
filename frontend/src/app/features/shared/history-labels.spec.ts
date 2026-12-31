import { PARAMETER_FIELDS } from '../materials/material-format';
import { HistoryChange, HistoryEntry, entryLines, entryMark } from './history-labels';

const PART = { part: 'Housing' };
const PAIR = { part_a: 'Housing', part_b: 'Seal' };

function change(field: string, over: Partial<HistoryChange> = {}): HistoryChange {
  return { field, subject: {}, old: null, new: null, unit: null, ...over };
}

/** The lines as a sighted user reads them. */
function read(changes: HistoryChange[], kind: HistoryEntry['kind'] = 'changed'): string[] {
  return entryLines({ kind, changes }).map((line) =>
    'text' in line ? line.text : `${line.label}: ${line.old} → ${line.new}`,
  );
}

describe('history labels', () => {
  const EVERY_SETUP_CODE: [HistoryChange, string][] = [
    [change('setup.name', { old: 'Seal A', new: 'Seal B' }), 'Name: Seal A → Seal B'],
    [change('setup.source', { new: 'Seal A' }), 'Duplicated from Seal A'],
    [change('geometry.pending_file', { new: 'b.step' }), 'Geometry file uploaded: b.step'],
    [change('geometry.file', { old: 'a.step', new: 'b.step' }), 'Geometry: a.step → b.step'],
    [change('geometry.parts', { old: 2, new: 3 }), '3 parts (before: 2)'],
    [change('geometry.removed_assignments', { old: 1, new: 0 }), 'Removed: 1 material assignment'],
    [change('geometry.removed_fixations', { old: 2, new: 0 }), 'Removed: 2 fixations'],
    [change('geometry.removed_movements', { old: 1, new: 0 }), 'Removed: 1 movement'],
    [change('geometry.removed_forces', { old: 1, new: 0 }), 'Removed: 1 force'],
    [change('geometry.removed_contacts', { old: 1, new: 0 }), 'Removed: 1 contact'],
    [change('geometry.import_failed', { subject: { file: 'b.step' } }), 'Reading b.step failed'],
    [
      change('part.name', { subject: PART, old: 'Housing', new: 'Cover' }),
      'Part name: Housing → Cover',
    ],
    [
      change('part.mesh_size', { subject: PART, old: 0.4, new: 0.25, unit: 'mm' }),
      'Maximum mesh size of Housing: 0.4 mm → 0.25 mm',
    ],
    [
      change('part.material', { subject: PART, new: 'NBR 70' }),
      'Material of Housing: not set → NBR 70',
    ],
    [
      change('part.material_values', { subject: { ...PART, material: 'NBR 70' }, old: 1, new: 2 }),
      'Material NBR 70 of Housing updated to the current library values',
    ],
    [
      change('part.fixation', { subject: PART, old: ['x'], new: ['x', 'y', 'z'] }),
      'Fixed directions of Housing: x → x, y and z',
    ],
    [
      change('part.movement', { subject: PART, new: { x: 0, y: -4, z: 0 }, unit: 'mm' }),
      'Movement of Housing: not set → 4 mm in −y',
    ],
    [
      change('part.force', { subject: PART, old: { x: 1, y: 0, z: -2.5 }, unit: 'N' }),
      'Force on Housing: (1, 0, −2.5) N → not set',
    ],
    [
      change('contact', { subject: PAIR, new: 'present' }),
      'Contact between Housing and Seal added',
    ],
    [
      change('contact.friction', { subject: PAIR, old: 0.1, new: 0 }),
      'Coefficient of friction between Housing and Seal: 0.1 → 0',
    ],
    [change('owner', { old: 'Anna', new: 'Bert' }), 'Owner: Anna → Bert'],
    [change('sharing', { subject: { group: 'Seals' }, new: 'shared' }), 'Shared with Seals'],
  ];

  it('REQ-CH-002: every setup field code of the data model has a label', () => {
    for (const [one, words] of EVERY_SETUP_CODE) {
      expect(read([one])).toEqual([words]);
    }
  });

  const EVERY_MATERIAL_CODE: [HistoryChange, string][] = [
    [change('material.name', { old: 'NBR 70', new: 'NBR 75' }), 'Name: NBR 70 → NBR 75'],
    [change('material.source', { new: 'Steel' }), 'Copied from Steel'],
    [
      change('material.model', { old: 'neo_hooke', new: 'mooney_rivlin' }),
      'Model: Neo-Hooke → Mooney-Rivlin',
    ],
    [
      change('material.density', { old: 1250, new: 1300.5, unit: 'kg/m3' }),
      'Density: 1250 kg/m³ → 1300.5 kg/m³',
    ],
    [
      change('material.parameter', {
        subject: { parameter: 'bulk_modulus_mpa' },
        old: 183,
        new: 200,
        unit: 'MPa',
      }),
      'Bulk modulus: 183 MPa → 200 MPa',
    ],
    [
      change('material.parameter', { subject: { parameter: 'poissons_ratio' }, new: 0.49 }),
      'Poisson’s ratio: not set → 0.49',
    ],
    [
      change('material.hardness', { old: 70, unit: 'Shore A' }),
      'Estimated from hardness: 70 Shore A → not set',
    ],
  ];

  it('REQ-CH-011: every material field code of the data model reads as on the input screen', () => {
    for (const [one, words] of EVERY_MATERIAL_CODE) {
      expect(read([one])).toEqual([words]);
    }
  });

  it('REQ-CH-011: every parameter of every model has the label of the input screen', () => {
    for (const field of Object.values(PARAMETER_FIELDS).flat()) {
      const one = change('material.parameter', { subject: { parameter: field.key }, new: 1 });
      expect(read([one])).toEqual([`${field.label}: not set → 1`]);
    }
  });

  it('an unknown model or parameter is shown as the code', () => {
    expect(read([change('material.model', { old: 'yeoh', new: 'ogden' })])).toEqual([
      'Model: Yeoh → ogden',
    ]);
    const unknown = change('material.parameter', { subject: { parameter: 'd1' }, new: 2 });
    expect(read([unknown])).toEqual(['d1: not set → 2']);
  });

  it('REQ-CH-002: what is taken away reads as such', () => {
    expect(read([change('contact', { subject: PAIR, old: 'present' })])).toEqual([
      'Contact between Housing and Seal deleted',
    ]);
    expect(read([change('sharing', { subject: { group: 'Seals' }, old: 'shared' })])).toEqual([
      'No longer shared with Seals',
    ]);
  });

  it('REQ-CH-013, REQ-CH-017: an upload names the failed one it replaces, a removal its file', () => {
    expect(read([change('geometry.pending_file', { old: 'a.step', new: 'b.step' })])).toEqual([
      'Geometry file uploaded: b.step (instead of the failed upload a.step)',
    ]);
    expect(read([change('geometry.pending_file', { old: 'a.step' })])).toEqual([
      'Failed upload removed: a.step',
    ]);
  });

  it('REQ-CH-071: geometry entries read "Geometry: <old file> → <new file>" and "<n> parts (before: <m>)" and are marked "by processing"', () => {
    const changes = [
      change('geometry.file', { new: 'b.step' }),
      change('geometry.parts', { old: 0, new: 1 }),
      change('geometry.removed_assignments', { old: 2, new: 0 }),
      change('geometry.removed_contacts', { old: 1, new: 0 }),
    ];
    expect(read(changes, 'geometry_imported')).toEqual([
      'Geometry: not set → b.step',
      '1 part (before: 0)',
      'Removed: 2 material assignments, 1 contact',
    ]);
    expect(entryMark('processing')).toBe('by processing');
    expect(entryMark('administrator')).toBe('by an administrator');
    expect(entryMark('request')).toBeNull();
  });

  it('REQ-CH-007, REQ-CH-030: first entries without a change say what they are', () => {
    expect(read([], 'created')).toEqual(['Created']);
    expect(read([], 'baseline')).toEqual(['History starts here']);
  });

  it('an unknown field code is shown as the code', () => {
    expect(read([change('part.colour', { old: 'red', new: 'blue' })])).toEqual([
      'part.colour: red → blue',
    ]);
    expect(read([change('toString', { new: true })])).toEqual(['toString: not set → true']);
  });
});
