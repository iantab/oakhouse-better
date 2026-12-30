// "Similar rooms nearby" on a building's page.
import { price, typeOf } from './filter';
import type { Translator } from './i18n';
import type { IndexProperty, IndexUnit, SearchIndex } from './types';

const MAX_KM = 5;
/** How far a price can be outside the building's own price range: 20%. */
const PRICE_MARGIN = 0.2;
/** Rooms that come free later than this are left out. */
const MAX_WAIT_DAYS = 60;

export interface SimilarBuilding {
  p: IndexProperty;
  /** Distance as the crow flies; null when one of the two has no place on the map, but they share a ward. */
  km: number | null;
  /** How many of its rooms are similar and free now or soon, and the lowest monthly price among those. */
  rooms: number;
  from: number;
  /** When they come free, e.g. "2 free now". */
  free: string;
}

interface Room {
  /** Private room, dorm… in a share house; otherwise what sort of home (see typeOf). */
  kind: string;
  price: number;
  /** Who can rent it, when not everyone. */
  only: 'w' | 'm' | null;
  /** The date it comes free: null for now, '' when the operator only says soon. */
  free: string | null;
}

interface Listed {
  p: IndexProperty;
  all: Room[];
  open: Room[];
}

const listings = new WeakMap<SearchIndex, Map<number, Listed>>();

/** Every building's priced rooms, worked out once per index: a build asks for thousands of buildings. */
function listed(index: SearchIndex) {
  let byId = listings.get(index);
  if (!byId) {
    const women = index.amenities.indexOf('women_only');
    const men = index.amenities.indexOf('men_only');
    const only = (u: IndexUnit) => (u.am.includes(women) ? 'w' : u.am.includes(men) ? 'm' : null);
    const latest = new Date((Date.parse(index.updated) || 0) + MAX_WAIT_DAYS * 86_400_000).toISOString().slice(0, 10);
    byId = new Map(index.properties.map((p) => [p.id, { p, all: [], open: [] }]));
    for (const u of index.units) {
      const monthly = price(u);
      const building = byId.get(u.p);
      if (monthly == null || !building) continue;
      const type = typeOf(building.p, u);
      // The apartments in share houses and social residences are let furnished on flexible terms, like flexapt
      const kind = u.rc ?? (type === 'share' || type === 'social' ? 'flexapt' : type);
      const room: Room = { kind, price: monthly, only: only(u), free: u.s === 's' ? (u.d ?? '') : null };
      building.all.push(room);
      if (u.s !== 'f' && (room.free ?? '') <= latest) building.open.push(room);
    }
    listings.set(index, byId);
  }
  return byId;
}

function distance(a: IndexProperty, b: IndexProperty) {
  if (a.lat == null || a.lng == null || b.lat == null || b.lng == null) return null;
  const north = (a.lat - b.lat) * 111.2;
  const east = (a.lng - b.lng) * 111.2 * Math.cos((a.lat * Math.PI) / 180);
  return Math.hypot(north, east);
}

/** The closest buildings with a free room of the same kind and about the same price as this building's. */
export function similarNearby(index: SearchIndex, id: number, t: Translator, limit = 4): SimilarBuilding[] {
  const buildings = listed(index);
  const here = buildings.get(id);
  if (!here) return [];

  const ranges = new Map<string, { min: number; max: number }>();
  for (const r of here.all) {
    const range = ranges.get(r.kind) ?? { min: Infinity, max: 0 };
    ranges.set(r.kind, { min: Math.min(range.min, r.price), max: Math.max(range.max, r.price) });
  }
  const similar = (r: Room) => {
    const range = ranges.get(r.kind);
    if (!range || r.price < range.min * (1 - PRICE_MARGIN) || r.price > range.max * (1 + PRICE_MARGIN)) return false;
    // Not everyone looking at this building can rent a women-only room, unless its own rooms are women-only
    return !r.only || here.all.every((own) => own.kind !== r.kind || own.only === r.only);
  };

  // Prefecture, region and ward; outside Tokyo a path stops at the city, which is too big to be nearby
  const ward = here.p.a.length === 3 ? here.p.a.join('/') : null;
  const found: SimilarBuilding[] = [];
  for (const { p, open } of buildings.values()) {
    if (p.id === id || !open.length) continue;
    const km = distance(here.p, p);
    if (km == null ? p.a.join('/') !== ward : km > MAX_KM) continue;
    const rooms = open.filter(similar);
    if (!rooms.length) continue;
    found.push({
      p,
      km,
      rooms: rooms.length,
      from: Math.min(...rooms.map((r) => r.price)),
      free: freeLabel(rooms.map((r) => r.free), t),
    });
  }
  const far = (s: SimilarBuilding) => s.km ?? MAX_KM;
  return found.sort((a, b) => far(a) - far(b) || a.from - b.from).slice(0, limit);
}

/** The lowest price can belong to a room that comes free later than the others, so this says how many it is about. */
function freeLabel(dates: Room['free'][], t: Translator) {
  const now = dates.filter((d) => d == null).length;
  if (now) return now === dates.length ? t('similar.freeNow') : t('similar.someFreeNow', { n: now });
  const [first] = dates.filter(Boolean).sort();
  if (!first) return t('similar.freeSoon');
  return t(dates.every((d) => d === first) ? 'similar.freeFrom' : 'similar.firstFrom', { date: first });
}

/** "350 m", "1.2 km". Addresses are only placed to within a block or so. */
export const distanceLabel = (km: number, t: Translator) =>
  km < 0.1 ? t('similar.under100m') : km < 0.975 ? `${Math.round(km * 20) * 50} m` : `${km.toFixed(1)} km`;
