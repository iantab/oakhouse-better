// Search logic shared by the conditions, results and map pages (and facets.ts, which counts each filter
// option). Runs in the browser against public/data/search-index.json.
import { STAYS, unitCost } from './cost';
import type { Text, Translator } from './i18n';
import { toJapanese, type PlaceNames } from './places';
import type { IndexProperty, IndexUnit, Operator, SearchIndex, Status } from './types';

export interface Query {
  areas: string[];
  stations: number[][];
  lines: string[];
  walk: number | null;
  rmin: number | null;
  rmax: number | null;
  types: string[];
  /** Operators: 'o' Oakhouse, 'x' Xross House. */
  ops: string[];
  /** Share-house room classes. */
  rc: string[];
  /** Building structures; 'none' matches listings that don't state one. */
  struct: string[];
  /** Max building age in years; `ageu` also keeps listings that don't state an age. */
  age: number | null;
  ageu: boolean;
  /** Room size bounds in m². */
  szmin: number | null;
  szmax: number | null;
  am: string[];
  avail: Status[];
  /** Move-in date (YYYY-MM-DD): only rooms free by then. `byu` also keeps "Soon" rooms with no date given. */
  by: string | null;
  byu: boolean;
  /** Length of stay in months: not a filter, but shows (and sorts by) what the whole stay costs. */
  stay: number | null;
  sort: (typeof SORTS)[number];
  page: number;
}

const SORTS = ['price', 'total', 'newest', 'walk', 'size', 'available'] as const;
/** Sort used when the URL has none (and left out of URLs). */
export const DEFAULT_SORT: Query['sort'] = 'price';

/** Availability ticked when the URL has no avail param. */
export const DEFAULT_AVAIL: Status[] = ['a', 's'];

export const PAGE_SIZE = 20;

/** Listing category → Type filter value. Types are by product, so both operators' flexible-lease
 *  furnished apartments share one type; the Operator filter tells them apart. */
const TYPE_OF: Record<string, string> = {
  SHAREHOUSE: 'share',
  'SOCIAL RESIDENCE': 'social',
  'OAKHOUSE APARTMENT': 'flexapt',
  'FURNISHED APARTMENT': 'flexapt',
  APARTMENT: 'apartment',
  'DETACHED HOUSE': 'house',
  'HOTEL STAY': 'hotel',
};

/** A room's Type filter value; 'other' when Oakhouse adds a category we don't know yet. */
export function typeOf(p: Pick<IndexProperty, 'c'>, u: Pick<IndexUnit, 'rc'>): string {
  const category = p.c.toUpperCase();
  // Mixed buildings: share-house rooms have a room class, the apartments don't
  if (category === 'APART & SHAREHOUSE') return u.rc ? 'share' : 'flexapt';
  return TYPE_OF[category] ?? 'other';
}

/** The filter options in words, in the order the form shows them. */
export const TYPE_LABELS: Record<string, Text> = {
  share: 'type.share',
  social: 'type.social',
  flexapt: 'type.furnished',
  apartment: 'type.apartment',
  house: 'type.house',
  hotel: 'type.hotel',
  other: 'common.other',
};
export const RC_LABELS: Record<string, Text> = { private: 'roomClass.private', semi: 'roomClass.semi', dorm: 'roomClass.dorm' };
export const STRUCT_LABELS: Record<string, Text> = { wood: 'structure.wood', steel: 'structure.steel', rc: 'structure.concrete', none: 'common.notStated' };

/** Type values from older links. */
const TYPE_ALIASES: Record<string, string> = { oakapt: 'flexapt' };

const CATEGORY_LABELS: Record<string, Text> = {
  SHAREHOUSE: 'type.share',
  'SOCIAL RESIDENCE': 'type.social',
  'OAKHOUSE APARTMENT': 'type.furnished',
  'FURNISHED APARTMENT': 'type.furnished',
  APARTMENT: 'type.apartment',
  'APART & SHAREHOUSE': 'type.mixed',
  'DETACHED HOUSE': 'type.house',
  'HOTEL STAY': 'type.hotel',
};

/** A building's category in words. New categories show as the operator writes them, without the capitals. */
export function categoryLabel(c: string, t: Translator) {
  const label = CATEGORY_LABELS[c.toUpperCase()];
  return label ? t(label) : c.charAt(0).toUpperCase() + c.slice(1).toLowerCase();
}

export const OPERATORS: Record<Operator, { name: Text; site: string; url: string }> = {
  o: { name: 'operator.oakhouse', site: 'oakhouse.jp', url: 'https://www.oakhouse.jp/eng/' },
  x: { name: 'operator.xross', site: 'x-house.co.jp', url: 'https://x-house.co.jp/en/' },
};

/** A real calendar date as YYYY-MM-DD (not 2027-02-31, which a date input would show as empty), else null. */
function isoDate(v: string | null) {
  const d = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v ? v : null;
}

const num = (v: string | null) => (v && !Number.isNaN(Number(v)) ? Number(v) : null);

export function parseQuery(params: URLSearchParams): Query {
  const multi = (name: string) =>
    params.getAll(name).flatMap((v) => v.split(',')).map((v) => v.trim()).filter(Boolean);
  const sort = params.get('sort');
  const stay = STAYS.find((m) => m === num(params.get('stay'))) ?? null;
  const avail = multi('avail').filter((v): v is Status => v === 'a' || v === 's' || v === 'f');
  return {
    areas: multi('area'),
    stations: multi('st').map((v) => v.split('.').map(Number).filter((n) => !Number.isNaN(n))),
    lines: multi('line'),
    walk: num(params.get('walk')),
    rmin: num(params.get('rmin')),
    rmax: num(params.get('rmax')),
    types: multi('type').map((t) => TYPE_ALIASES[t] ?? t),
    ops: multi('op'),
    rc: multi('rc'),
    struct: multi('struct'),
    age: num(params.get('age')),
    ageu: params.get('ageu') === '1',
    szmin: num(params.get('szmin')),
    szmax: num(params.get('szmax')),
    am: multi('am'),
    // Older links used status=all ("include full rooms")
    avail: avail.length ? avail : params.get('status') === 'all' ? ['a', 's', 'f'] : [...DEFAULT_AVAIL],
    by: isoDate(params.get('by')),
    byu: params.get('byu') === '1',
    stay,
    // A total needs a length of stay
    sort: SORTS.find((s) => s === sort && (s !== 'total' || stay != null)) ?? DEFAULT_SORT,
    page: Math.max(1, num(params.get('page')) ?? 1),
  };
}

// ------------------------------------------------------------------------------------ filters

/** A room under test, with its building and the building's shortest walk to a picked (or any) station. */
export interface Candidate {
  p: IndexProperty;
  u: IndexUnit;
  walk: number | null;
}

/**
 * One filter group (a form field, or two for building age). `criterion` reads the group's settings from
 * the query once; `test` checks a room against them. facets.ts counts an option by testing rooms against
 * `option(field, value)`, the criterion that picking that option would give (null: nothing to count).
 */
export interface Filter<C = unknown> {
  fields: string[];
  /** Must-have-all groups (amenities): picking another option only narrows, so only rooms that already
   *  match everything count towards its options. */
  narrowing?: boolean;
  criterion(q: Query, index: SearchIndex): C;
  option(field: string, value: string, q: Query, index: SearchIndex): C | null;
  test(c: Candidate, crit: C): boolean;
}

/** Ticked-any-of checkboxes: nothing ticked matches everything. */
const anyOf = (field: string, picked: (q: Query) => string[], value: (c: Candidate) => string | null): Filter<string[]> => ({
  fields: [field],
  criterion: picked,
  option: (_, v) => [v],
  test: (c, crit) => crit.length === 0 || crit.includes(value(c) ?? ''),
});

/** A min/max dropdown. Rooms the listing gives no value for don't match once a bound is set. */
const bound = (field: 'walk' | 'rmin' | 'rmax' | 'szmin' | 'szmax', value: (c: Candidate) => number | null): Filter<number | null> => {
  const isMin = field.endsWith('min');
  return {
    fields: [field],
    criterion: (q) => q[field],
    option: (_, v) => Number(v),
    test: (c, limit) => {
      if (limit == null) return true;
      const x = value(c);
      return x != null && (isMin ? x >= limit : x <= limit);
    },
  };
};

const THIS_YEAR = new Date().getFullYear();

/** Building age: the dropdown plus "Include listings with unknown age", which counts only the unknown ones. */
const buildingAge: Filter<{ max: number | null; unknown: boolean; onlyUnknown?: boolean }> = {
  fields: ['age', 'ageu'],
  criterion: (q) => ({ max: q.age, unknown: q.ageu }),
  option: (field, v, q) =>
    field === 'age' ? { max: Number(v), unknown: q.ageu } : q.age == null ? null : { max: q.age, unknown: true, onlyUnknown: true },
  test: ({ p }, { max, unknown, onlyUnknown }) => {
    if (max == null) return true;
    if (p.y == null) return unknown;
    return !onlyUnknown && Math.max(0, THIS_YEAR - p.y) <= max;
  },
};

/** Move-in date: rooms free by then, plus "Include rooms with no date given", which counts only those.
 *  Dates are YYYY-MM-DD, so they compare as text. */
const moveIn: Filter<{ by: string | null; unknown: boolean; onlyUnknown?: boolean }> = {
  fields: ['by', 'byu'],
  criterion: (q) => ({ by: q.by, unknown: q.byu }),
  option: (field, v, q) =>
    field === 'by' ? { by: v, unknown: q.byu } : q.by == null ? null : { by: q.by, unknown: true, onlyUnknown: true },
  test: ({ u }, { by, unknown, onlyUnknown }) => {
    if (by == null) return true;
    if (u.s === 's' && u.d == null) return unknown;
    return !onlyUnknown && (u.s === 'a' || (u.d != null && u.d <= by));
  },
};

/** Must-have amenities (index positions; keys the index doesn't know are ignored, e.g. from old links). */
const amenities: Filter<number[]> = {
  fields: ['am'],
  narrowing: true,
  criterion: (q, index) => q.am.map((k) => index.amenities.indexOf(k)).filter((i) => i >= 0),
  option: (_, v, _q, index) => [index.amenities.indexOf(v)],
  test: ({ u }, wanted) => wanted.every((i) => u.am.includes(i)),
};

export const price = (u: IndexUnit) => u.t ?? u.r;

const NEW_FOR_DAYS = 7;
/** Whether a room that became free at `since` still counts as new in data from `updated`. */
export const isNew = (since: string | undefined, updated: string) =>
  since != null && Date.parse(updated) - Date.parse(since) < NEW_FOR_DAYS * 86_400_000;

/** Whether the map can show a building (the scraper doesn't find coordinates for every address). */
export const hasLocation = (p: IndexProperty): p is IndexProperty & { lat: number; lng: number } => p.lat != null && p.lng != null;

/** Every filter group a room must pass, besides the location picks (see eachCandidate). */
export const FILTERS: Filter<any>[] = [
  anyOf('op', (q) => q.ops, ({ p }) => p.o),
  anyOf('type', (q) => q.types, ({ p, u }) => typeOf(p, u)),
  anyOf('struct', (q) => q.struct, ({ p }) => p.b ?? 'none'),
  buildingAge,
  bound('walk', (c) => c.walk),
  bound('rmin', ({ u }) => price(u)),
  bound('rmax', ({ u }) => price(u)),
  bound('szmin', ({ u }) => u.sz),
  bound('szmax', ({ u }) => u.sz),
  anyOf('rc', (q) => q.rc, ({ u }) => u.rc),
  anyOf('avail', (q) => q.avail, ({ u }) => u.s),
  moveIn,
  amenities,
];

/** The building's shortest walk to a station that satisfies the station/line picks (any station when none
 *  are picked), or undefined when it isn't in the picked areas or near a picked station. */
function locate(p: IndexProperty, q: Query, wanted: Set<number>): number | null | undefined {
  if (q.areas.length) {
    const path = p.a.join('/');
    if (!q.areas.some((a) => path === a || path.startsWith(a + '/'))) return undefined;
  }
  const anyStation = wanted.size === 0 && q.lines.length === 0;
  let best: number | null = null;
  for (const [, walk, lines, ids] of p.st) {
    if (walk == null) continue;
    if (!anyStation && !ids.some((id) => wanted.has(id)) && !lines.some((l) => q.lines.includes(l))) continue;
    if (best == null || walk < best) best = walk;
  }
  return anyStation || best != null ? best : undefined;
}

/** Call `fn` for every room whose building is in the picked areas / near the picked stations. */
export function eachCandidate(index: SearchIndex, q: Query, fn: (c: Candidate) => void) {
  const wanted = new Set(q.stations.flat());
  const located = new Map<number, { p: IndexProperty; walk: number | null }>();
  for (const p of index.properties) {
    const walk = locate(p, q, wanted);
    if (walk !== undefined) located.set(p.id, { p, walk });
  }
  for (const u of index.units) {
    const hit = located.get(u.p);
    if (hit) fn({ p: hit.p, u, walk: hit.walk });
  }
}

// ------------------------------------------------------------------------------------ search

export interface Group {
  prop: IndexProperty;
  units: IndexUnit[];
  walk: number | null;
}

export function search(index: SearchIndex, q: Query): { groups: Group[]; unitCount: number } {
  const criteria = FILTERS.map((f) => f.criterion(q, index));
  const groups = new Map<number, Group>();
  let unitCount = 0;
  eachCandidate(index, q, (c) => {
    for (let i = 0; i < FILTERS.length; i++) if (!FILTERS[i].test(c, criteria[i])) return;
    unitCount++;
    let g = groups.get(c.p.id);
    if (!g) groups.set(c.p.id, (g = { prop: c.p, units: [], walk: c.walk }));
    g.units.push(c.u);
  });

  const sortPrice = (u: IndexUnit) => price(u) ?? Infinity;
  const sortTotal = (p: IndexProperty, u: IndexUnit) => unitCost(p, u, q.stay ?? 1)?.total ?? Infinity;
  const statusRank = { a: 0, s: 1, f: 2 } as const;
  for (const { prop, units } of groups.values()) {
    const cost = q.sort === 'total' ? (u: IndexUnit) => sortTotal(prop, u) : sortPrice;
    units.sort((a, b) => statusRank[a.s] - statusRank[b.s] || cost(a) - cost(b));
  }
  const list = [...groups.values()];
  const minPrice = (g: Group) => Math.min(...g.units.map(sortPrice));
  const minTotal = (g: Group) => Math.min(...g.units.map((u) => sortTotal(g.prop, u)));
  const maxSize = (g: Group) => Math.max(...g.units.map((u) => u.sz ?? 0));
  const firstDate = (g: Group) =>
    Math.min(...g.units.map((u) => (u.s === 'a' ? 0 : u.d ? Date.parse(u.d) : Infinity)));
  const newest = (g: Group) => g.units.reduce((max, u) => ((u.fs ?? '') > max ? u.fs! : max), '');
  const sorters: Record<Query['sort'], (a: Group, b: Group) => number> = {
    price: (a, b) => minPrice(a) - minPrice(b),
    total: (a, b) => minTotal(a) - minTotal(b),
    newest: (a, b) => newest(b).localeCompare(newest(a)) || minPrice(a) - minPrice(b),
    walk: (a, b) => (a.walk ?? 99) - (b.walk ?? 99) || minPrice(a) - minPrice(b),
    size: (a, b) => maxSize(b) - maxSize(a),
    available: (a, b) => firstDate(a) - firstDate(b) || minPrice(a) - minPrice(b),
  };
  list.sort(sorters[q.sort]);
  return { groups: list, unitCount };
}

let indexPromise: Promise<SearchIndex> | null = null;
/** Download the listings, once per page. On a Japanese page with Japanese place names. */
export function loadIndex(t: Translator): Promise<SearchIndex> {
  indexPromise ??= (async () => {
    const get = async (file: string) => {
      const r = await fetch(import.meta.env.BASE_URL + file);
      if (!r.ok) throw new Error(`${file}: HTTP ${r.status}`);
      return r.json();
    };
    const index = get('data/search-index.json');
    if (t.lang !== 'ja') return index;
    const names: PlaceNames = await get('ja/places.json').catch(() => ({ areas: {}, stations: {} })); // English will do
    return toJapanese(await index, names);
  })();
  return indexPromise;
}
