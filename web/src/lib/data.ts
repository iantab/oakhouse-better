// Build-time access to the scraper's output in src/data/.
// Files are read from disk (not imported) so a fresh clone without data still builds;
// run `npm run data:pull` or the scraper to get real listings.
import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import type { AreaNode, Amenity, Building, Line, Meta, SearchIndex, Station } from './types';

const DATA_DIR = join(process.cwd(), 'src', 'data');
/** The browser's search index; the line picker reads it at build time too. */
const INDEX_PATH = join(process.cwd(), 'public', 'data', 'search-index.json');

function load<T>(name: string, fallback: T, path = join(DATA_DIR, name)): T {
  try {
    return JSON.parse(readFileSync(path, 'utf-8')) as T;
  } catch {
    console.warn(`[data] ${path} not found; using empty data`);
    return fallback;
  }
}

let cache: {
  index: SearchIndex;
  areas: AreaNode[];
  lines: Line[];
  stations: Station[];
  amenities: { groups: Record<string, string>; items: Amenity[] };
  meta: Meta;
} | null = null;

const DATA_FILES = ['areas.json', 'lines.json', 'stations.json', 'amenities.json', 'meta.json'].map((n) => join(DATA_DIR, n));
let cacheStamp = '';

/** Modification times of the data files: the dev server reloads them when the scraper rewrites one. */
function dataStamp(paths = [...DATA_FILES, INDEX_PATH]) {
  return paths
    .map((path) => {
      try {
        return statSync(path).mtimeMs;
      } catch {
        return 0;
      }
    })
    .join();
}

export function getData() {
  // Builds read the files once; the dev server re-reads them after they change, so regenerated data
  // shows up on refresh without restarting it.
  if (import.meta.env.DEV) {
    const stamp = dataStamp();
    if (stamp !== cacheStamp) {
      cache = null;
      cacheStamp = stamp;
    }
  }
  cache ??= {
    index: load<SearchIndex>('search-index.json', { updated: '', amenities: [], properties: [], units: [] }, INDEX_PATH),
    areas: load<AreaNode[]>('areas.json', []),
    lines: load<Line[]>('lines.json', []),
    stations: load<Station[]>('stations.json', []),
    amenities: load('amenities.json', { groups: {}, items: [] as Amenity[] }),
    meta: load<Meta>('meta.json', { updated: '', properties: 0, units: 0, available: 0 }),
  };
  return cache;
}

export interface LineStation {
  ids: number[];
  name: string;
  properties: number;
  units: number;
}

/** Lines that have at least one property within walking distance, with those stations. */
export function linesWithListings(maxWalk = 20) {
  const { index, lines } = getData();
  const unitCounts = new Map<number, number>();
  for (const u of index.units) unitCounts.set(u.p, (unitCounts.get(u.p) ?? 0) + 1);
  const byLine = new Map<string, Map<string, LineStation>>();
  for (const p of index.properties) {
    // Only OSM-matched stations carry line ids; operator-listed fallbacks have none
    for (const [name, walk, lineIds, osmIds] of p.st) {
      if (walk == null || walk > maxWalk) continue;
      for (const lineId of lineIds) {
        const stations = byLine.get(lineId) ?? new Map<string, LineStation>();
        byLine.set(lineId, stations);
        const entry = stations.get(name) ?? { ids: [], name, properties: 0, units: 0 };
        entry.ids = [...new Set([...entry.ids, ...osmIds])];
        entry.properties += 1;
        entry.units += unitCounts.get(p.id) ?? 0;
        stations.set(name, entry);
      }
    }
  }
  // A station needs the same ids (the picker's value for it) under each of its lines, but listings on
  // different sides of a big station reach different parts of it, so share them between its entries
  const shared = new Map<string, Set<number>>();
  const entries = [...byLine.values()].flatMap((stations) => [...stations.values()]);
  for (const s of entries) {
    const known = new Set(s.ids.flatMap((id) => [...(shared.get(`${s.name}|${id}`) ?? [id])]));
    for (const id of known) shared.set(`${s.name}|${id}`, known);
  }
  for (const s of entries) s.ids = [...shared.get(`${s.name}|${s.ids[0]}`)!].sort((a, b) => a - b);
  return lines
    .filter((l) => byLine.has(l.id))
    .map((l) => ({
      ...l,
      stations: [...byLine.get(l.id)!.values()].sort((a, b) => a.name.localeCompare(b.name)),
    }))
    .sort((a, b) => (a.operator ?? '').localeCompare(b.operator ?? '') || a.name.localeCompare(b.name));
}

const BUILDINGS_PATH = join(DATA_DIR, 'buildings.json');
let buildings: Building[] | null = null;
let buildingsById: Map<string, Building> | null = null;
let buildingsStamp = '';

/** Every building page's data. Separate from getData() so only the building pages load this big file. */
export function getBuildings(): Building[] {
  if (import.meta.env.DEV) {
    const stamp = dataStamp([BUILDINGS_PATH]);
    if (stamp !== buildingsStamp) {
      buildings = null;
      buildingsById = null;
      buildingsStamp = stamp;
    }
  }
  buildings ??= load<Building[]>('buildings.json', []);
  return buildings;
}

/** One building by id. Pages look themselves up here rather than taking getStaticPaths props, because the dev
 *  server caches those props until restart; this way regenerated data shows up on refresh. */
export function getBuilding(id: string): Building | undefined {
  const all = getBuildings();
  buildingsById ??= new Map(all.map((b) => [String(b.id), b]));
  return buildingsById.get(id);
}
