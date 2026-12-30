// Looking up and comparing saved rooms (the /shortlist/ page).
import { roomKey } from './shortlist';
import type { IndexProperty, IndexUnit, SearchIndex } from './types';

export interface ComparedRoom {
  key: string;
  p: IndexProperty;
  u: IndexUnit;
}

/** The rooms with these keys, in the same order, and the keys of rooms that are no longer listed. */
export function findRooms(index: SearchIndex, keys: string[]): { rooms: ComparedRoom[]; gone: string[] } {
  const wanted = new Set(keys);
  const buildings = new Map(index.properties.map((p) => [p.id, p]));
  const found = new Map<string, ComparedRoom>();
  for (const u of index.units) {
    const p = buildings.get(u.p);
    if (!p) continue;
    const key = roomKey(p.o, p.id, u.u);
    if (wanted.has(key)) found.set(key, { key, p, u });
  }
  const unique = [...wanted];
  return { rooms: unique.flatMap((k) => found.get(k) ?? []), gone: unique.filter((k) => !found.has(k)) };
}

/** A building's stations, nearest first (the operators' own lists aren't always in that order). */
export const byWalk = (p: IndexProperty) => [...p.st].sort((a, b) => (a[1] ?? Infinity) - (b[1] ?? Infinity) || 0);

/** Positions of the best values: the lowest or highest. None when they are all the same, or only one is known. */
export function bestOf(values: (number | null | undefined)[], better: 'low' | 'high'): Set<number> {
  const known = values.filter((v) => v != null);
  const best = better === 'low' ? Math.min(...known) : Math.max(...known);
  if (known.length < 2 || known.every((v) => v === best)) return new Set();
  return new Set(values.flatMap((v, i) => (v === best ? [i] : [])));
}
