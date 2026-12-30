// The stations that have listings nearby, for the line & station picker and the search box.
import type { IndexProperty, SearchIndex } from './types';

export interface ListedStation {
  name: string;
  /** Its parts on the map (each operator maps its own), which together are the station's `st` value in a search. */
  ids: number[];
  /** Empty when we don't know which lines stop there. */
  lines: Set<string>;
  /** Slug of the prefecture that listings nearby are in. Near a border the station itself can be in the next one. */
  prefecture: string | undefined;
  /** Rooms within walking distance. */
  units: number;
}

/** Stations with at least one room within `maxWalk` minutes, by name. */
export function listedStations(index: SearchIndex, maxWalk = 20): ListedStation[] {
  const roomCount = new Map<number, number>();
  for (const u of index.units) roomCount.set(u.p, (roomCount.get(u.p) ?? 0) + 1);

  // Listings on different sides of a big station reach different parts of it, so parts that any listing
  // reaches together are one station
  type Found = { name: string; ids: Set<number>; lines: Set<string>; buildings: Set<IndexProperty> };
  const byPart = new Map<number, Found>();
  for (const p of index.properties) {
    if (!roomCount.has(p.id)) continue;
    for (const [name, walk, lines, ids] of p.st) {
      // Stations we couldn't find on the map have no ids, so a search can't ask for them
      if (walk == null || walk > maxWalk || !ids.length) continue;
      // Stops without a line or an English name aren't railway stations (a temple's slope car, a park ride)
      if (!lines.length && !/[a-z]/i.test(name)) continue;
      const station: Found = { name, ids: new Set(ids), lines: new Set(lines), buildings: new Set([p]) };
      for (const known of new Set(ids.map((id) => byPart.get(id)))) {
        if (!known) continue;
        station.name = known.name; // some are spelled in more than one way
        known.ids.forEach((id) => station.ids.add(id));
        known.lines.forEach((line) => station.lines.add(line));
        known.buildings.forEach((p) => station.buildings.add(p));
      }
      for (const id of station.ids) byPart.set(id, station);
    }
  }
  return [...new Set(byPart.values())]
    .map(({ name, ids, lines, buildings }) => ({
      name,
      lines,
      ids: [...ids].sort((a, b) => a - b),
      prefecture: [...buildings].find((p) => p.a.length)?.a[0],
      units: [...buildings].reduce((n, p) => n + roomCount.get(p.id)!, 0),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}
