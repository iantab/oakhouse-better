import { describe, expect, it } from 'vitest';
import { translator } from '../src/lib/i18n';
import { distanceLabel, similarNearby } from '../src/lib/similar';
import type { IndexProperty, IndexUnit, SearchIndex } from '../src/lib/types';
import { index as sample } from './sample';

/** About this many km north of building 1. */
const north = (km: number): Partial<IndexProperty> => ({ lat: 35.6 + km / 111.2 });
type Listing = [building: Partial<IndexProperty>, ...rooms: Partial<IndexUnit>[]];

/** Building 1 as given, then 2, 3… each with its rooms (a free private room for ¥60,000 unless it says). */
const listings = (...all: Listing[]): SearchIndex => ({
  ...sample,
  amenities: ['women_only', 'men_only'],
  properties: all.map(([p], i) => ({ ...sample.properties[0], id: i + 1, ...p })),
  units: all.flatMap(([, ...rooms], i) => rooms.map((r, j) => ({ ...sample.units[0], p: i + 1, u: `${i}-${j}`, t: 60000, rc: 'private' as const, am: [], ...r }))),
});
const t = translator('en');
const ids = (index: SearchIndex, limit?: number) => similarNearby(index, 1, t, limit).map((s) => s.p.id);

describe('similarNearby', () => {
  it('lists the closest first, up to the limit and 5 km', () => {
    const index = listings([{}, {}], [north(3), {}], [north(-1), {}], [north(2), {}], [north(6), {}]);
    expect(ids(index)).toEqual([3, 4, 2]);
    expect(ids(index, 2)).toEqual([3, 4]);
    expect(similarNearby(index, 1, t)[0].km).toBeCloseTo(1);
  });
  it('only counts rooms that are free now or soon', () => {
    const index = listings([{}, { s: 'f' }], [north(1), { s: 'f' }], [north(2), { s: 's' }, { s: 'f' }]);
    expect(similarNearby(index, 1, t)).toMatchObject([{ p: { id: 3 }, rooms: 1 }]);
  });
  it('wants the same kind of room', () => {
    const index = listings([{}, {}], [north(1), { rc: 'dorm' }], [north(2), { rc: null }], [north(3), {}]);
    expect(ids(index)).toEqual([4]);
  });
  it('keeps standard leases apart from furnished apartments, also those in a social residence', () => {
    const home = { rc: null };
    const index = listings(
      [{ c: 'SOCIAL RESIDENCE' }, home],
      [{ c: 'APARTMENT', ...north(1) }, home],
      [{ c: 'FURNISHED APARTMENT', ...north(2) }, home],
      [{ c: 'HOTEL STAY', ...north(3) }, home],
      [{ c: 'SOCIAL RESIDENCE', ...north(4) }, home],
    );
    expect(ids(index)).toEqual([3, 5]);
  });
  it("allows prices up to 20% outside the building's own", () => {
    const index = listings([{}, { t: 50000 }, { t: 70000 }], [north(1), { t: 39000 }], [north(2), { t: 41000 }], [north(3), { t: 83000 }, { t: 90000 }], [north(4), { t: 85000 }]);
    expect(similarNearby(index, 1, t).map((s) => [s.p.id, s.rooms, s.from])).toEqual([[3, 1, 41000], [4, 1, 83000]]);
  });
  it('compares each kind of room with its own prices', () => {
    const index = listings([{}, { t: 30000, rc: 'dorm' }, { t: 90000 }], [north(1), { t: 90000, rc: 'dorm' }], [north(2), { t: 30000 }]);
    expect(ids(index)).toEqual([]);
  });
  it('suggests women-only rooms only when that is all this building has', () => {
    const women = [north(1), { am: [0] }] as Listing;
    expect(ids(listings([{}, {}, { am: [0] }], women))).toEqual([]);
    expect(ids(listings([{}, { am: [1] }], women))).toEqual([]);
    expect(ids(listings([{}, { am: [0] }], women))).toEqual([2]);
    expect(ids(listings([{}, { am: [0] }], [north(1), {}]))).toEqual([2]);
    // The dorm beds here are for everyone, but the private rooms aren't
    expect(ids(listings([{}, { am: [0] }, { rc: 'dorm', t: 30000 }], women))).toEqual([2]);
  });
  it('says when the first room comes free, up to two months ahead', () => {
    const soon = (d: string | null) => ({ s: 's' as const, d });
    const free = (...rooms: Partial<IndexUnit>[]) => similarNearby(listings([{}, {}], [north(1), ...rooms]), 1, t).map((s) => [s.rooms, s.free]);
    expect(free({}, {})).toEqual([[2, 'Free now']]);
    expect(free(soon('2027-02-01'), {})).toEqual([[2, '1 free now']]);
    expect(free(soon('2027-02-01'), soon('2027-01-10'), soon(null))).toEqual([[3, 'First one free from 2027-01-10']]);
    expect(free(soon(null))).toEqual([[1, 'Free soon']]);
    expect(free(soon('2027-02-27'), soon('2027-02-28'))).toEqual([[1, 'Free from 2027-02-27']]);
    expect(free(soon('2027-08-23'))).toEqual([]);
  });
  it('goes by the ward when a building has no place on the map', () => {
    const nowhere = { lat: null, lng: null };
    const elsewhere = { a: ['tokyo', 'shibuya-meguro', 'meguro'] };
    expect(similarNearby(listings([nowhere, {}], [north(1), {}], [{ ...north(1), ...elsewhere }, {}]), 1, t)).toMatchObject([{ p: { id: 2 }, km: null }]);
    expect(ids(listings([{}, {}], [nowhere, {}], [{ ...nowhere, ...elsewhere }, {}], [north(4), {}]))).toEqual([4, 2]);
    // A whole city is too big to be nearby
    for (const a of [[], ['kanagawa', 'yokohama']]) expect(ids(listings([{ ...nowhere, a }, {}], [{ ...nowhere, a }, {}]))).toEqual([]);
  });
  it('has nothing for a building without prices or a match', () => {
    expect(ids(listings([{}, { t: null, r: null }], [north(1), {}]))).toEqual([]);
    expect(similarNearby(listings([{}, {}]), 99, t)).toEqual([]);
    expect(similarNearby({ updated: '', amenities: [], properties: [], units: [] }, 1, t)).toEqual([]);
  });
});

describe('distanceLabel', () => {
  it.each([
    [0, 'under 100 m'],
    [0.12, '100 m'],
    [0.474, '450 m'],
    [0.97, '950 m'],
    [0.98, '1.0 km'],
    [2.34, '2.3 km'],
  ])('%s', (km, label) => expect(distanceLabel(km, t)).toBe(label));
});
