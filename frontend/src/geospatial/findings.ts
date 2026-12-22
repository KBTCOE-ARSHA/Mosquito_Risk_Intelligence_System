import { isPosition } from './validation';
import type { Position } from './types';

export const findingClasses = {
  visible_water: 'Visible water', open_construction_pit_or_basin: 'Construction pit or basin',
  storage_tank: 'Storage tank', open_container: 'Open container', debris_accumulation: 'Debris accumulation',
} as const;
export type FindingClass = keyof typeof findingClasses;
export interface Finding {
  id: string; className: FindingClass; label: string; areas: string[]; captureDate: string;
  position: Position | null; locationStatus: 'mapped' | 'awaiting_location_review';
  fieldStatus: string; evidenceCount: number; hasRestrictions: boolean;
}
export const findingColors: Record<FindingClass, string> = {
  visible_water: '#1976b9', open_construction_pit_or_basin: '#936237', storage_tank: '#7654a3',
  open_container: '#187e75', debris_accumulation: '#b66d29',
};
export function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}
export function parseFindings(value: unknown): Finding[] {
  if (!object(value) || value.version !== 1 || !Array.isArray(value.findings)) throw new Error('Invalid findings catalog.');
  const ids = new Set<string>();
  return value.findings.map((row: unknown) => {
    if (!object(row) || typeof row.id !== 'string' || !/^AF-[a-f0-9]{16}$/.test(row.id) || ids.has(row.id)
      || typeof row.className !== 'string' || !Object.hasOwn(findingClasses, row.className)
      || typeof row.label !== 'string' || !Array.isArray(row.areas) || !row.areas.every(a => typeof a === 'string')
      || typeof row.captureDate !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.captureDate)
      || !Number.isFinite(Date.parse(row.captureDate)) || new Date(row.captureDate).toISOString().slice(0, 10) !== row.captureDate
      || (row.position !== null && (!object(row.position) || typeof row.position.lat !== 'number' || typeof row.position.lng !== 'number' || !isPosition({ lat: row.position.lat, lng: row.position.lng })))
      || (row.locationStatus !== 'mapped' && row.locationStatus !== 'awaiting_location_review')
      || (row.locationStatus === 'mapped') !== (row.position !== null)
      || typeof row.fieldStatus !== 'string' || typeof row.evidenceCount !== 'number'
      || !Number.isInteger(row.evidenceCount) || row.evidenceCount < 0 || typeof row.hasRestrictions !== 'boolean') {
      throw new Error('Invalid or duplicate finding.');
    }
    ids.add(row.id);
    return { id: row.id, className: row.className as FindingClass, label: row.label, areas: row.areas,
      captureDate: row.captureDate, position: row.position as Position | null,
      locationStatus: row.locationStatus, fieldStatus: row.fieldStatus, evidenceCount: row.evidenceCount,
      hasRestrictions: row.hasRestrictions };
  });
}
