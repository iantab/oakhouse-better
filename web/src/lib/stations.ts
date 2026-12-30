// The stations that have listings nearby, for the line & station picker and the search box.
import type { SearchIndex } from './types';

export interface ListedStation {
  name: string;
  /** Its parts on the map (each operator maps its own), which together are the station's `st` value in a search. */
  ids: number[];
  lines: Set<string>;
  /** Rooms within walking distance. */
  units: number;
}

/** Stations with at least one listing within `maxWalk` minutes, by name. */
export function listedStations(index: SearchIndex, maxWalk = 20): ListedStation[] {
  const roomCount = new Map<number, number>();
  for (const u of index.units) roomCount.set(u.p, (roomCount.get(u.p) ?? 0) + 1);

  // Listings on different sides of a big station reach different parts of it, so parts that any listing
  // reaches together are one station
  const byPart = new Map<string, { name: string; ids: Set<number>; lines: Set<string>; buildings: Set<number> }>();
  for (const p of index.properties) {
    for (const [name, walk, lines, ids] of p.st) {
      // Stations we couldn't find on the map have no ids, so a search can't ask for them
      if (walk == null || walk > maxWalk || !ids.length) continue;
      const station = { name, ids: new Set(ids), lines: new Set(lines), buildings: new Set([p.id]) };
      for (const known of new Set(ids.map((id) => byPart.get(`${name}|${id}`)))) {
        known?.ids.forEach((id) => station.ids.add(id));
        known?.lines.forEach((line) => station.lines.add(line));
        known?.buildings.forEach((id) => station.buildings.add(id));
      }
      for (const id of station.ids) byPart.set(`${name}|${id}`, station);
    }
  }
  return [...new Set(byPart.values())]
    .map(({ name, ids, lines, buildings }) => ({
      name,
      lines,
      ids: [...ids].sort((a, b) => a - b),
      units: [...buildings].reduce((n, id) => n + (roomCount.get(id) ?? 0), 0),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}
