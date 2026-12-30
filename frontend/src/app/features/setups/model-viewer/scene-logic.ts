/**
 * The parts of the 3D preview that need no GPU, so they can be unit-tested (REQ-SI-025).
 * `model-viewer.ts` holds everything that touches three.js and the canvas.
 */

/** Red, green, blue as numbers from 0 to 1. */
export type Rgb = [number, number, number];

export interface ViewerColors {
  background: Rgb;
  /** Unselected parts. */
  part: Rgb;
  /** The selected part. */
  highlight: Rgb;
}

interface NamedNode {
  name: string;
  parent: NamedNode | null;
}

/** The body a picked object belongs to: the nearest ancestor whose name is a body ID. */
export function bodyIdForObject(
  object: NamedNode | null,
  bodyIds: ReadonlySet<string>,
): string | null {
  for (let node = object; node; node = node.parent) {
    if (bodyIds.has(node.name)) {
      return node.name;
    }
  }
  return null;
}

interface ShownNode {
  visible: boolean;
  parent: ShownNode | null;
}

/**
 * Whether a node is drawn: it and every ancestor are visible. The three.js raycaster also
 * hits hidden objects, so a pick checks this (REQ-ME-042).
 */
export function isShown(object: ShownNode | null): boolean {
  if (!object) {
    return false;
  }
  for (let node: ShownNode | null = object; node; node = node.parent) {
    if (!node.visible) {
      return false;
    }
  }
  return true;
}

/** What the viewer shows: the solids of a geometry, or the mesh edges of a setup (REQ-ME-040). */
export type PreviewSource =
  | { kind: 'geometry'; geometryId: string }
  | { kind: 'mesh'; setupId: string; meshKey: string | null };

export function previewSource(
  mode: 'geometry' | 'mesh',
  geometryId: string | null,
  setupId: string | null,
  meshKey: string | null,
): PreviewSource | null {
  if (mode === 'mesh') {
    return setupId === null ? null : { kind: 'mesh', setupId, meshKey };
  }
  return geometryId === null ? null : { kind: 'geometry', geometryId };
}

/** Equal sources need no new download; a new mesh changes only the mesh source. */
export function samePreviewSource(a: PreviewSource | null, b: PreviewSource | null): boolean {
  if (a === null || b === null) {
    return a === b;
  }
  if (a.kind === 'geometry' && b.kind === 'geometry') {
    return a.geometryId === b.geometryId;
  }
  if (a.kind === 'mesh' && b.kind === 'mesh') {
    return a.setupId === b.setupId && a.meshKey === b.meshKey;
  }
  return false;
}

/** Which bodies get the highlight material and which return to the base material. */
export function highlightChange(
  previous: string | null,
  next: string | null,
): { highlight: string[]; base: string[] } {
  if (previous === next) {
    return { highlight: [], base: [] };
  }
  return { highlight: next ? [next] : [], base: previous ? [previous] : [] };
}

/** A pointer that barely moved between down and up is a click; otherwise the view was turned. */
export function isClick(
  down: { x: number; y: number },
  up: { x: number; y: number },
  tolerancePx = 4,
): boolean {
  return Math.hypot(up.x - down.x, up.y - down.y) <= tolerancePx;
}

/** Distance from which a sphere of `radius` fills the narrower side of the view. */
export function cameraDistance(radius: number, verticalFovDeg: number, aspect: number): number {
  const vertical = (verticalFovDeg * Math.PI) / 180 / 2;
  const half = aspect >= 1 ? vertical : Math.atan(Math.tan(vertical) * aspect);
  return Math.max(radius, 1e-6) / Math.sin(half);
}

/**
 * The length in model units (mm) that `pixels` cover at `distance` from a perspective camera.
 * three.js counts a line as hit within 1 unit of the ray by default, which is more than a
 * thin part is wide, so the mesh view picks edges within a few pixels instead (REQ-ME-041).
 */
export function pixelsToWorld(
  pixels: number,
  distance: number,
  verticalFovDeg: number,
  viewportHeightPx: number,
): number {
  const visibleHeight = 2 * distance * Math.tan((verticalFovDeg * Math.PI) / 180 / 2);
  return (pixels * visibleHeight) / Math.max(viewportHeightPx, 1);
}

/** Reads a colour as a browser reports it for a computed style. Alpha is ignored. */
export function parseCssColor(value: string): Rgb {
  const text = value.trim();
  const hex = /^#([0-9a-f]{6})$/i.exec(text);
  if (hex) {
    const n = parseInt(hex[1], 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }
  const call = /^(rgba?|color)\(([^)]*)\)$/i.exec(text);
  if (call) {
    const numbers = call[2]
      .replace(/^srgb\s+/i, '')
      .split('/')[0]
      .split(/[\s,]+/)
      .filter(Boolean)
      .map(Number);
    if (numbers.length >= 3 && numbers.slice(0, 3).every(Number.isFinite)) {
      const scale = call[1].toLowerCase() === 'color' ? 1 : 255;
      return [numbers[0] / scale, numbers[1] / scale, numbers[2] / scale];
    }
  }
  throw new Error(`Cannot read the colour "${value}".`);
}

// The card the view sits on, the selected part in honey and the other parts (REQ-DL-009).
const TOKENS = {
  background: '--app-card',
  highlight: '--app-selected-part',
  part: '--app-viewer-part',
} as const;

/**
 * The viewer's colours, taken from the theme tokens so the preview follows light and dark
 * (REQ-FE-013). `resolve` returns the computed colour of a token; it throws for a token that
 * does not exist, so a renamed token is noticed instead of painting black.
 */
export function viewerColors(resolve: (token: string) => string): ViewerColors {
  const read = (token: string): Rgb => {
    const value = resolve(token);
    if (!value) {
      throw new Error(`Theme token ${token} has no value.`);
    }
    return parseCssColor(value);
  };
  return {
    background: read(TOKENS.background),
    highlight: read(TOKENS.highlight),
    part: read(TOKENS.part),
  };
}
