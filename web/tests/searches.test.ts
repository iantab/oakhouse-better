import { beforeEach, describe, expect, test, vi } from 'vitest';
import { describeSearch } from '../src/lib/describe';
import { parseQuery, search } from '../src/lib/filter';
import { translator } from '../src/lib/i18n';
import { findSearch, newRooms, openSearch, removeSearch, restoreSearch, savedSearches, saveSearch, searchNews } from '../src/lib/searches';
import { index } from './sample';

const params = (q: string) => new URLSearchParams(q);
const [MON, TUE, WED] = ['2026-12-28T09:00:00+00:00', '2026-12-29T09:00:00+00:00', '2026-12-30T09:00:00+00:00'];

beforeEach(() => {
  const items = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => items.get(k) ?? null, setItem: (k: string, v: string) => items.set(k, v) });
});

describe('saved searches', () => {
  test('a search is the same one in another order, sorting, page or length of stay', () => {
    saveSearch(params('area=tokyo&rmax=60000&sort=walk&page=3'), 'Tokyo', 'en', MON);
    expect(savedSearches()).toEqual([{ query: '?area=tokyo&rmax=60000&sort=walk', name: 'Tokyo', lang: 'en', seen: MON, before: MON }]);
    expect(findSearch(params('rmax=60000&area=tokyo&stay=6'))?.name).toBe('Tokyo');
    expect(findSearch(params('area=tokyo'))).toBeUndefined();
    saveSearch(params('rmax=60000&area=tokyo'), 'Again', 'en', TUE);
    expect(savedSearches()).toHaveLength(1);
  });

  test('what is new stays marked until there are newer listings', () => {
    saveSearch(params('area=tokyo'), 'Tokyo', 'en', MON);
    expect(openSearch(params('area=tokyo'), MON)).toMatchObject({ seen: MON, before: MON });
    expect(openSearch(params('area=tokyo'), TUE)).toMatchObject({ seen: TUE, before: MON });
    expect(openSearch(params('area=tokyo'), TUE)).toMatchObject({ seen: TUE, before: MON }); // reloaded
    expect(openSearch(params('area=tokyo'), WED)).toMatchObject({ seen: WED, before: TUE });
    expect(savedSearches()).toHaveLength(1);
    expect(openSearch(params('area=osaka'), WED)).toBeUndefined();
  });

  test('a removed search can be put back as it was', () => {
    saveSearch(params(''), 'Anywhere', 'en', MON);
    const [saved] = savedSearches();
    removeSearch(saved);
    expect(savedSearches()).toEqual([]);
    restoreSearch(saved);
    expect(savedSearches()).toEqual([saved]);
  });

  test('counts the rooms that became free since the last visit', () => {
    // In the sample, room 2a became free on 28 December and 4a on the 29th
    const { groups } = search(index, parseQuery(params('')));
    expect(['2026-12-27', '2026-12-28T00:00:00+00:00', '2026-12-29T00:00:00+00:00'].map((t) => newRooms(groups, t))).toEqual([2, 1, 0]);
    const saved = { query: '?area=tokyo/shibuya-meguro', name: '', seen: '2026-12-27', before: '' };
    expect(searchNews(saved, index)).toEqual({ rooms: 3, fresh: 1 });
  });

  test('ignores what it cannot read, and works without storage', () => {
    localStorage.setItem('searches', '[{"query":"?a=b"},null,3]');
    expect(savedSearches()).toEqual([]);
    vi.stubGlobal('localStorage', undefined);
    saveSearch(params('area=osaka'), 'Osaka', 'en', MON);
    expect(findSearch(params('area=osaka'))?.name).toBe('Osaka');
  });
});

test.each([
  ['', 'Tokyo'],
  ['avail=s&avail=a', 'Tokyo'],
  ['avail=a&rmin=40000&rmax=60000', 'Tokyo · Available only · ¥40,000–¥60,000'],
  ['type=share&type=social&rc=private&walk=10&am=aircon', 'Tokyo · ≤ 10 min walk · Share house or Social residence · Private room · Air conditioner'],
  ['szmin=10&age=0&struct=none&op=x&by=2027-01-15', 'Tokyo · free by 2027-01-15 · from 10 m² · Xross House · structure not stated · new building'],
])('names a search: %s', (q, name) => {
  expect(describeSearch('Tokyo', parseQuery(params(q)), { aircon: 'Air conditioner' }, translator('en'))).toBe(name);
});
