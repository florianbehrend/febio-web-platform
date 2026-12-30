import {
  bodyIdForObject,
  cameraDistance,
  highlightChange,
  isClick,
  isShown,
  parseCssColor,
  pixelsToWorld,
  previewSource,
  samePreviewSource,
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

  it('REQ-ME-040: a new mesh reloads only the mesh view, not the geometry', () => {
    const geometry = previewSource('geometry', 'g1', 's1', 'mesh-v1');
    expect(geometry).toEqual({ kind: 'geometry', geometryId: 'g1' });
    expect(samePreviewSource(geometry, previewSource('geometry', 'g1', 's1', 'mesh-v2'))).toBe(
      true,
    );
    expect(samePreviewSource(geometry, previewSource('geometry', 'g2', 's1', 'mesh-v1'))).toBe(
      false,
    );

    const mesh = previewSource('mesh', 'g1', 's1', 'mesh-v1');
    expect(mesh).toEqual({ kind: 'mesh', setupId: 's1', meshKey: 'mesh-v1' });
    expect(samePreviewSource(mesh, previewSource('mesh', 'g1', 's1', 'mesh-v2'))).toBe(false);
    expect(samePreviewSource(mesh, previewSource('mesh', 'g2', 's1', 'mesh-v1'))).toBe(true);
    expect(samePreviewSource(mesh, geometry)).toBe(false);

    expect(previewSource('geometry', null, 's1', null)).toBeNull();
    expect(previewSource('mesh', 'g1', null, null)).toBeNull();
    expect(samePreviewSource(null, null)).toBe(true);
    expect(samePreviewSource(null, geometry)).toBe(false);
  });

  it('REQ-ME-041: an edge counts as picked only within a few pixels, far below 1 mm up close', () => {
    // 45° view, 50 mm away, 500 px high: 41.4 mm are visible, so 3 px are about 0.25 mm.
    expect(pixelsToWorld(3, 50, 45, 500)).toBeCloseTo(0.2485, 4);
    expect(pixelsToWorld(3, 50, 45, 500)).toBeLessThan(1.8 / 2); // well inside an O-ring section
    // Twice as far, twice the size; a canvas of no height does not divide by zero.
    expect(pixelsToWorld(3, 100, 45, 500)).toBeCloseTo(2 * pixelsToWorld(3, 50, 45, 500), 9);
    expect(Number.isFinite(pixelsToWorld(3, 50, 45, 0))).toBe(true);
  });

  it('REQ-ME-042: a hidden part, or a node inside one, cannot be picked', () => {
    const scene = { visible: true, parent: null };
    const hiddenPart = { visible: false, parent: scene };
    const shownPart = { visible: true, parent: scene };
    expect(isShown({ visible: true, parent: hiddenPart })).toBe(false);
    expect(isShown(hiddenPart)).toBe(false);
    expect(isShown({ visible: true, parent: shownPart })).toBe(true);
    expect(isShown(null)).toBe(false);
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

  it('REQ-DL-009: viewerColors paints the card, the selected part and the other parts from their tokens', () => {
    const tokens: Record<string, string> = {
      '--app-card': 'rgb(255, 255, 255)',
      '--app-selected-part': 'rgb(0, 0, 255)',
      '--app-viewer-part': 'rgb(128, 128, 128)',
    };
    expect(viewerColors((token) => tokens[token])).toEqual({
      background: [1, 1, 1],
      highlight: [0, 0, 1],
      part: [128 / 255, 128 / 255, 128 / 255],
    });
  });

  it('viewerColors throws when a token is missing, so a renamed token is noticed', () => {
    expect(() => viewerColors(() => '')).toThrow(/--app-card/);
  });
});
