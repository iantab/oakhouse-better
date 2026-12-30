// "Similar rooms nearby" on a building's page.
import { price } from './filter';
import type { IndexProperty, IndexUnit, SearchIndex } from './types';

const MAX_KM = 5;
/** How far a price can be outside the building's own price range: 20%. */
const PRICE_MARGIN = 0.2;

export interface SimilarBuilding {
  p: IndexProperty;
  /** Distance as the crow flies; null when one of the two has no place on the map, but they share a ward or city. */
  km: number | null;
  /** How many of its rooms are similar and free now or soon, and the lowest monthly price among those. */
  rooms: number;
  from: number;
}

interface Room {
  /** Private room, dorm… for share houses; everything else is a whole home. */
  kind: string;
  price: number;
  /** Who can rent it, when not everyone. */
  only: 'w' | 'm' | null;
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
    byId = new Map(index.properties.map((p) => [p.id, { p, all: [], open: [] }]));
    for (const u of index.units) {
      const monthly = price(u);
      const building = byId.get(u.p);
      if (monthly == null || !building) continue;
      const room: Room = { kind: u.rc ?? 'home', price: monthly, only: only(u) };
      building.all.push(room);
      if (u.s !== 'f') building.open.push(room);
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
export function similarNearby(index: SearchIndex, id: number, limit = 4): SimilarBuilding[] {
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
    // Women-only rooms are no use to everyone, unless this building has them too
    return !r.only || here.all.some((own) => own.only === r.only);
  };

  const area = here.p.a.join('/');
  const found: SimilarBuilding[] = [];
  for (const { p, open } of buildings.values()) {
    if (p.id === id || !open.length) continue;
    const km = distance(here.p, p);
    if (km == null ? !area || p.a.join('/') !== area : km > MAX_KM) continue;
    const prices = open.filter(similar).map((r) => r.price);
    if (prices.length) found.push({ p, km, rooms: prices.length, from: Math.min(...prices) });
  }
  const far = (s: SimilarBuilding) => s.km ?? MAX_KM;
  return found.sort((a, b) => far(a) - far(b) || a.from - b.from).slice(0, limit);
}

/** "350 m", "1.2 km". Addresses are only placed to within a block or so. */
export const distanceLabel = (km: number) =>
  km < 0.1 ? 'under 100 m' : km < 0.975 ? `${Math.round(km * 20) * 50} m` : `${km.toFixed(1)} km`;
