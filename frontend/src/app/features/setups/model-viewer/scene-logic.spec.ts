import {
  bodyIdForObject,
  cameraDistance,
  highlightChange,
  isClick,
  parseCssColor,
  viewerColors,
} from './scene-logic';

describe('viewer logic without a GPU (REQ-SI-025)', () => {
  it('bodyIdForObject walks up to the node whose name is a body ID', () => {
    const bodies = new Set(['body-1', 'body-2']);
    const scene = { name: 'Scene', parent: null };
    const node = { name: 'body-2', parent: scene };
    const mesh = { name: 'mesh_0', parent: { name: 'group', parent: node } };
    expect(bodyIdForObject(mesh, bodies)).toBe('body-2');
    expect(bodyIdForObject(node, bodies)).toBe('body-2');
    expect(bodyIdForObject(scene, bodies)).toBeNull();
    expect(bodyIdForObject(null, bodies)).toBeNull();
  });

  it('highlightChange names the meshes that change their material', () => {
    expect(highlightChange(null, 'a')).toEqual({ highlight: ['a'], base: [] });
    expect(highlightChange('a', 'b')).toEqual({ highlight: ['b'], base: ['a'] });
    expect(highlightChange('a', null)).toEqual({ highlight: [], base: ['a'] });
    expect(highlightChange('a', 'a')).toEqual({ highlight: [], base: [] });
    expect(highlightChange(null, null)).toEqual({ highlight: [], base: [] });
  });

  it('isClick tells a click from a drag that turned the view', () => {
    expect(isClick({ x: 100, y: 100 }, { x: 102, y: 101 })).toBe(true);
    expect(isClick({ x: 100, y: 100 }, { x: 100, y: 100 })).toBe(true);
    expect(isClick({ x: 100, y: 100 }, { x: 110, y: 100 })).toBe(false);
  });

  it('cameraDistance fits a sphere into the narrower side of the view', () => {
    // 90° vertical field of view: a sphere of radius 1 fits at distance sqrt(2).
    expect(cameraDistance(1, 90, 1)).toBeCloseTo(Math.SQRT2, 6);
    expect(cameraDistance(2, 90, 2)).toBeCloseTo(2 * Math.SQRT2, 6);
    // A portrait view is limited by its width, so the camera stands further away.
    expect(cameraDistance(1, 90, 0.5)).toBeGreaterThan(cameraDistance(1, 90, 1));
    expect(cameraDistance(0, 45, 1)).toBeGreaterThan(0);
  });
});

describe('viewer colours from the theme (REQ-FE-013)', () => {
  it('parseCssColor reads the notations a browser returns for a computed colour', () => {
    expect(parseCssColor('rgb(255, 0, 51)')).toEqual([1, 0, 0.2]);
    expect(parseCssColor('rgba(0, 128, 255, 0.5)')).toEqual([0, 128 / 255, 1]);
    expect(parseCssColor('rgb(10 20 30 / 80%)')).toEqual([10 / 255, 20 / 255, 30 / 255]);
    expect(parseCssColor('color(srgb 0.25 0.5 1)')).toEqual([0.25, 0.5, 1]);
    expect(parseCssColor('#ff8000')).toEqual([1, 128 / 255, 0]);
    expect(() => parseCssColor('')).toThrow();
    expect(() => parseCssColor('light-dark(red, blue)')).toThrow(/light-dark/);
  });

  it('viewerColors resolves the three theme tokens the viewer paints with', () => {
    const tokens: Record<string, string> = {
      '--mat-sys-surface-container-low': 'rgb(255, 255, 255)',
      '--mat-sys-primary': 'rgb(0, 0, 255)',
      '--mat-sys-outline': 'rgb(128, 128, 128)',
    };
    expect(viewerColors((token) => tokens[token])).toEqual({
      background: [1, 1, 1],
      highlight: [0, 0, 1],
      part: [128 / 255, 128 / 255, 128 / 255],
    });
  });

  it('viewerColors throws when a token is missing, so a renamed token is noticed', () => {
    expect(() => viewerColors(() => '')).toThrow(/--mat-sys-surface-container-low/);
  });
});
