export interface Vector {
  x: number;
  y: number;
  z: number;
}

export type Axis = '+x' | '-x' | '+y' | '-y' | '+z' | '-z';
export type Component3 = 'x' | 'y' | 'z';

export const COMPONENTS: Component3[] = ['x', 'y', 'z'];
export const AXES: { value: Axis; label: string }[] = [
  { value: '+x', label: '+x' },
  { value: '-x', label: '−x' },
  { value: '+y', label: '+y' },
  { value: '-y', label: '−y' },
  { value: '+z', label: '+z' },
  { value: '-z', label: '−z' },
];

/** A number as text, with a real minus sign. */
export function formatNumber(value: number): string {
  return String(value).replace('-', '−');
}

/** The axis and size of a vector along one axis; null for any other vector. */
export function alongAxis(vector: Vector): { axis: Axis; amount: number } | null {
  const moved = COMPONENTS.filter((c) => vector[c] !== 0);
  if (moved.length !== 1) {
    return null;
  }
  const value = vector[moved[0]];
  return { axis: `${value < 0 ? '-' : '+'}${moved[0]}` as Axis, amount: Math.abs(value) };
}

/** "4 mm in −y" along one axis, "(10, 0, −2.5) N" otherwise (REQ-SI-056). */
export function describeVector(vector: Vector, unit: string): string {
  const single = alongAxis(vector);
  if (single) {
    const axis = AXES.find((a) => a.value === single.axis)?.label ?? single.axis;
    return `${formatNumber(single.amount)} ${unit} in ${axis}`;
  }
  return `(${COMPONENTS.map((c) => formatNumber(vector[c])).join(', ')}) ${unit}`;
}

/** "x", "x and z", "x, y and z". */
export function listed(names: string[]): string {
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0];
}
