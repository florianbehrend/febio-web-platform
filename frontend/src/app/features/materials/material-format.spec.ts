import { BULK_MODULUS_LOW_WARNING, STIFFNESS_LOST_WARNING, yeohWarnings } from './material-format';

/** The same cases as backend/tests/unit/test_material_warnings.py: the API is the authority. */
describe('yeohWarnings (REQ-SI-108)', () => {
  const REFERENCE = { c10_mpa: 0.3901, c20_mpa: -0.0048, c30_mpa: 0.0015, bulk_modulus_mpa: 2000 };

  it('REQ-SI-108: the reference values give no warning', () => {
    expect(yeohWarnings(REFERENCE)).toEqual([]);
  });

  for (const [c20, c30] of [
    [0, 0],
    [0.1, 0],
    [0, 0.1],
    [0.1, 0.1],
    [-0.1, 0.1],
    [-0.34, 0.1],
  ]) {
    it(`REQ-SI-108: C20 ${c20} and C30 ${c30} keep the stiffness`, () => {
      expect(yeohWarnings({ ...REFERENCE, c20_mpa: c20, c30_mpa: c30 })).toEqual([]);
    });
  }

  for (const [c20, c30] of [
    [-5, -5],
    [0.1, -0.001],
    [0, -0.001],
    [-0.001, 0],
    [-0.35, 0.1],
  ]) {
    it(`REQ-SI-108: C20 ${c20} and C30 ${c30} lose the stiffness`, () => {
      expect(yeohWarnings({ ...REFERENCE, c20_mpa: c20, c30_mpa: c30 })).toEqual([
        STIFFNESS_LOST_WARNING,
      ]);
    });
  }

  it('REQ-SI-108: the limit C20² = 3 · C10 · C30 itself is warned about', () => {
    expect(yeohWarnings({ ...REFERENCE, c10_mpa: 3, c20_mpa: -3, c30_mpa: 1 })).toEqual([
      STIFFNESS_LOST_WARNING,
    ]);
  });

  for (const [bulk, warned] of [
    [0.001, true],
    [39, true],
    [39.01, false],
    [40, false],
  ] as const) {
    it(`REQ-SI-108: a bulk modulus of ${bulk} MPa is ${warned ? '' : 'not '}below 100 times C10`, () => {
      expect(yeohWarnings({ ...REFERENCE, bulk_modulus_mpa: bulk })).toEqual(
        warned ? [BULK_MODULUS_LOW_WARNING] : [],
      );
    });
  }

  it('REQ-SI-108: both warnings come in a fixed order', () => {
    expect(
      yeohWarnings({ c10_mpa: 0.39, c20_mpa: -5, c30_mpa: -5, bulk_modulus_mpa: 0.001 }),
    ).toEqual([STIFFNESS_LOST_WARNING, BULK_MODULUS_LOW_WARNING]);
  });

  it('REQ-SI-108: missing or invalid values give no warning', () => {
    expect(yeohWarnings({})).toEqual([]);
    expect(yeohWarnings({ ...REFERENCE, c10_mpa: null, c30_mpa: -1 })).toEqual([]);
    expect(yeohWarnings({ ...REFERENCE, c10_mpa: -1, c30_mpa: -1 })).toEqual([]);
    expect(yeohWarnings({ ...REFERENCE, c20_mpa: null, c30_mpa: -1 })).toEqual([]);
    expect(yeohWarnings({ ...REFERENCE, bulk_modulus_mpa: 0 })).toEqual([]);
  });
});
