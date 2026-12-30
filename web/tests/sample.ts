// A small search index: four buildings with a room or more each.
import { parseQuery } from '../src/lib/filter';
import type { IndexProperty, IndexUnit, SearchIndex } from '../src/lib/types';

const building = (id: number, p: Partial<IndexProperty>): IndexProperty => ({
  id, o: 'o', k: 'h', c: 'SHAREHOUSE', n: `Building ${id}`, a: ['tokyo', 'shibuya-meguro', 'shibuya'], w: 'Shibuya',
  lat: 35.6, lng: 139.7, b: 'wood', y: 2000, st: [], ...p,
});
const room = (p: number, u: string, r: Partial<IndexUnit>): IndexUnit => ({
  p, u, n: u, s: 'a', d: null, r: 50000, t: 60000, sz: 10, f: 1, rt: 'Single Room', rc: 'private', am: [], l: '#', ...r,
});

export const index: SearchIndex = {
  updated: '2026-12-29T00:00:00+00:00',
  amenities: ['aircon', 'desk', 'no_deposit'],
  properties: [
    building(1, { st: [['Shibuya', 5, ['yamanote'], [101, 102]], ['Ebisu', 12, ['yamanote', 'hibiya'], [103]]] }),
    building(2, { a: ['tokyo', 'shibuya-meguro', 'meguro'], st: [['Meguro', 9, ['yamanote'], [104]]], b: 'rc', y: null }),
    building(3, { o: 'x', k: 'a', c: 'FURNISHED APARTMENT', a: ['saitama', 'niza'], st: [['Shiki', null, [], []]], b: null, y: new Date().getFullYear() - 3 }),
    building(4, { c: 'APARTMENT', k: 'a', a: ['tokyo', 'shibuya-meguro-2', 'ota'], st: [['Kamata', 3, ['keihin'], [105]]] }),
  ],
  units: [
    room(1, '1a', { t: 60000, am: [0, 1] }),
    room(1, '1b', { t: 45000, s: 's', d: '2027-01-15', am: [0], sz: 7 }),
    room(1, '1c', { t: 40000, s: 'f' }),
    room(2, '2a', { fs: '2026-12-28T00:00:00+00:00', t: 80000, rc: 'dorm', sz: null, am: [0, 1, 2] }),
    room(3, '3a', { t: null, r: 70000, rc: null, s: 's', d: null, sz: 20 }),
    room(4, '4a', { fs: '2026-12-29T00:00:00+00:00', pd: 58000, t: 55000, rc: null, sz: 25, s: 's', d: '2027-03-01' }),
  ],
};

export const query = (search: string) => parseQuery(new URLSearchParams(search));
