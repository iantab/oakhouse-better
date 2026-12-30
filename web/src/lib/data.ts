// Build-time access to the scraper's output in src/data/.
// Files are read from disk (not imported) so a fresh clone without data still builds;
// run `npm run data:pull` or the scraper to get real listings.
import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { listedStations } from './stations';
import type { LocationNames } from './form';
import { operatorUrl, translator, type Lang } from './i18n';
import { eachArea, placeNames, toJapanese } from './places';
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

interface Data {
  index: SearchIndex;
  areas: AreaNode[];
  lines: Line[];
  stations: Station[];
  amenities: { groups: Record<string, string>; items: Amenity[] };
  meta: Meta;
}
let cache: Data | null = null;
let japanese: Data | null = null;

/** The same data with the names in Japanese, as far as we have them. */
function inJapanese(data: Data): Data {
  const t = translator('ja');
  const area = (a: AreaNode): AreaNode => ({ ...a, name: a.name_ja ?? a.name, children: a.children.map(area) });
  return {
    ...data,
    index: toJapanese(data.index, placeNames(data.index, data.areas, data.stations)),
    areas: data.areas.map(area),
    lines: data.lines.map((l) => ({ ...l, name: l.name_ja ?? l.name, operator: l.operator && t.data(l.operator) })),
    stations: data.stations.map((s) => ({ ...s, name: s.name_ja ?? s.name })),
    amenities: {
      groups: Object.fromEntries(Object.entries(data.amenities.groups).map(([key, label]) => [key, t.data(label)])),
      items: data.amenities.items.map((a) => ({ ...a, label: t.data(a.label) })),
    },
  };
}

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

/** What the scraper collected, with names in this language. */
export function getData(lang: Lang = 'en'): Data {
  // Builds read the files once; the dev server re-reads them after they change, so regenerated data
  // shows up on refresh without restarting it.
  if (import.meta.env.DEV) {
    const stamp = dataStamp();
    if (stamp !== cacheStamp) {
      cache = japanese = null;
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
  return lang === 'ja' ? (japanese ??= inJapanese(cache)) : cache;
}

/** Names of the lines and areas that can be in a search's address, for describeLocation() in the browser. */
export function locationNames(lang: Lang): LocationNames {
  const { lines, areas } = getData(lang);
  const names: LocationNames = { lines: Object.fromEntries(lines.map((l) => [l.id, l.name])), areas: {} };
  eachArea(areas, (a, path) => (names.areas[path] = a.name));
  return names;
}

/** Lines that have rooms within walking distance, with those stations. The last one, without an id, holds the
 *  stations we know no line for. */
export function linesWithListings(lang: Lang) {
  const { index, lines } = getData(lang);
  const stations = listedStations(index);
  const known = lines
    .map((l) => ({ ...l, stations: stations.filter((s) => s.lines.has(l.id)) }))
    .sort((a, b) => (a.operator ?? '').localeCompare(b.operator ?? '') || a.name.localeCompare(b.name));
  const onLine = new Set(known.flatMap((l) => l.stations));
  const rest = { id: null, name: translator(lang)('lines.otherLines'), name_ja: null, ref: null, operator: null, colour: null, stations: stations.filter((s) => !onLine.has(s)) };
  return [...known, rest].filter((l) => l.stations.length);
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
export function getBuilding(id: string, lang: Lang = 'en'): Building | undefined {
  const all = getBuildings();
  buildingsById ??= new Map(all.map((b) => [String(b.id), b]));
  const b = buildingsById.get(id);
  if (!b || lang !== 'ja') return b;

  const { index, areas } = getData('ja');
  const names = new Map<string, string>();
  eachArea(areas, (a, path) => names.set(path, a.name));
  const area = b.area ?? [];
  const nameOf = (parts: number) => names.get(area.slice(0, parts).join('/'));
  const stations = index.properties.find((p) => p.id === b.id)?.st;
  return {
    ...b,
    prefecture: nameOf(1) ?? b.prefecture,
    region: nameOf(2) ?? b.region,
    ward: nameOf(area.length) ?? b.ward, // outside Tokyo the region is the city, and the path ends there
    ...(b.ext ? { ext: operatorUrl(b.ext, lang) } : {}),
    ...(stations ? { stations: stations.map(([name, walk, lines]) => [name, walk, lines]) } : {}),
    rooms: b.rooms.map((r) => ({ ...r, url: operatorUrl(r.url, lang) })),
  };
}
