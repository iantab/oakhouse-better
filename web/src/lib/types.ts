// Shapes of the JSON written by scraper/build.py.

/** Operator: o = Oakhouse, x = Xross House. */
export type Operator = 'o' | 'x';

/** Room status: available, soon, full. */
export type Status = 'a' | 's' | 'f';

/** Share-house room class (both operators' wording normalised). */
export type RoomClass = 'private' | 'semi' | 'dorm';

/** A building in the search index (public/data/search-index.json), which the browser filters. */
export interface IndexProperty {
  id: number;
  o: Operator;
  k: 'h' | 'a';
  /** Listing category, e.g. SHAREHOUSE (see typeOf in filter.ts). */
  c: string;
  n: string;
  /** Area path: prefecture / region / ward slugs. */
  a: string[];
  w: string | null;
  lat: number | null;
  lng: number | null;
  /** Oakhouse only: the building's page on oakhouse.jp (Xross rooms each have their own page, in `l`). */
  h?: string;
  /** Building structure: wood / steel / rc, null when not stated. */
  b: string | null;
  /** Year built; null when the listing doesn't say. */
  y: number | null;
  /** Fee for moving out, when the operator charges one. */
  mo?: number;
  st: [name: string, walk: number | null, lines: string[], ids: number[]][];
}

/** A room or apartment unit in the search index. */
export interface IndexUnit {
  p: number;
  u: string;
  n: string;
  s: Status;
  /** Available-from date (YYYY-MM-DD) for rooms available soon. */
  d: string | null;
  r: number | null;
  /** Monthly total (rent + maintenance). */
  t: number | null;
  sz: number | null;
  f: number | null;
  rt: string | null;
  /** Share-house room class; null for apartments. */
  rc: RoomClass | null;
  /** Indexes into SearchIndex.amenities. */
  am: number[];
  /** Where the unit opens: its own page or anchor on the operator's site, else the building page. */
  l: string;
  /** When it became free (available or soon): the `updated` time of the scrape that first saw it so. Left out for
   *  full rooms and rooms that already were free when recording started. */
  fs?: string;
  /** Monthly total before a recent price drop. */
  pd?: number;
  /** Contract / registration fee, when stated. */
  fe?: number;
  /** Standard leases: Oakhouse's estimate of what is paid up front, first month included. */
  ic?: number;
}

export interface SearchIndex {
  updated: string;
  amenities: string[];
  properties: IndexProperty[];
  units: IndexUnit[];
}

export interface AreaNode {
  slug: string;
  name: string;
  name_ja: string | null;
  properties: number;
  units: number;
  children: AreaNode[];
}

export interface Line {
  id: string;
  name: string;
  name_ja: string | null;
  ref: string | null;
  operator: string | null;
  colour: string | null;
  type: string | null;
}

export interface Station {
  id: number;
  name: string;
  name_ja: string | null;
  slug: string;
  lat: number;
  lng: number;
  operator: string | null;
  lines: string[];
}

export interface Amenity {
  key: string;
  label: string;
  group: 'room' | 'building' | 'contract';
}

export interface Meta {
  updated: string;
  /** Version of scraper/ that made the data (see .github/scripts/should-scrape.sh); null for a local run. */
  scraper?: string | null;
  properties: number;
  units: number;
  available: number;
  operators?: Partial<Record<'oakhouse' | 'xross', { properties: number; units: number }>>;
}

/** A room on a building page (buildings.json). Optional fields are omitted when the source doesn't say. */
export interface BuildingRoom {
  id: string;
  number: string;
  status: 'available' | 'soon' | 'full';
  from?: string;
  rent?: number;
  maint?: number;
  total?: number;
  /** When it became free and the monthly total before a recent price drop, as in IndexUnit's `fs` and `pd`. */
  since?: string;
  was?: number;
  /** One-time contract / registration fee. */
  fee?: number;
  /** Standard leases: Oakhouse's estimate of what is paid up front, first month included. */
  initial?: number;
  size?: number;
  floor?: number;
  type?: string;
  plan?: string;
  occ?: number;
  gender?: 'women' | 'men';
  /** Amenity keys for this room that aren't already listed for the whole building. */
  am?: string[];
  /** The room's own page on the operator's site. */
  url: string;
  /** Oakhouse brokered apartments: [label, value] fee rows. */
  fees?: [string, string][];
}

/** One building page's data, written by scraper/build.py. Facts only: no operator photos or descriptions. */
export interface Building {
  id: number;
  o: Operator;
  kind: 'house' | 'apartment';
  category: string;
  name: string;
  address?: string;
  address_ja?: string;
  postcode?: string;
  prefecture?: string;
  region?: string;
  ward?: string;
  area?: string[];
  lat?: number;
  lng?: number;
  /** Oakhouse only: its building page (Xross rooms each have their own). */
  ext?: string;
  /** Fee for moving out, when the operator charges one. */
  move_out?: number;
  /** [name, walk minutes, line ids]. */
  stations?: [string, number | null, string[]][];
  structure?: 'wood' | 'steel' | 'rc';
  built?: number;
  facts?: [string, string][];
  terms?: string[];
  discounts?: string[];
  /** Building and contract amenity keys shared by every room. */
  amenities?: string[];
  rooms: BuildingRoom[];
}
