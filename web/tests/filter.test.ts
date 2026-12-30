import { describe, expect, test } from 'vitest';
import { isNew, search } from '../src/lib/filter';
import { index, query } from './sample';

/** Room ids matching a query string, in result order. */
const rooms = (q: string) => search(index, query(q)).groups.flatMap((g) => g.units.map((u) => u.u));
const sorted = (q: string) => rooms(q).sort();

test('full rooms are left out unless asked for', () => {
  expect(sorted('')).toEqual(['1a', '1b', '2a', '3a', '4a']);
  expect(sorted('avail=f')).toEqual(['1c']);
  expect(sorted('status=all')).toEqual(['1a', '1b', '1c', '2a', '3a', '4a']); // older links
});

test('the number of rooms and buildings', () => {
  const { groups, unitCount } = search(index, query(''));
  expect([unitCount, groups.length]).toEqual([5, 4]);
});

describe('location', () => {
  test.each([
    ['area=tokyo', ['1a', '1b', '2a', '4a']],
    ['area=tokyo/shibuya-meguro', ['1a', '1b', '2a']], // not shibuya-meguro-2
    ['area=tokyo/shibuya-meguro/meguro&area=saitama', ['2a', '3a']],
    ['line=yamanote', ['1a', '1b', '2a']],
    ['st=101.102', ['1a', '1b']],
    ['st=104&line=hibiya', ['1a', '1b', '2a']],
    ['line=yamanote&area=saitama', []],
  ])('%s', (q, expected) => expect(sorted(q)).toEqual(expected));

  test('the walk is to the nearest picked station', () => {
    expect(sorted('walk=10')).toEqual(['1a', '1b', '2a', '4a']);
    expect(sorted('walk=10&st=103')).toEqual([]);
    expect(sorted('walk=12&st=103')).toEqual(['1a', '1b']);
  });
});

describe('filters', () => {
  test.each([
    ['rmax=60000', ['1a', '1b', '4a']],
    ['rmin=70000', ['2a', '3a']], // 3a has no total, so its rent counts
    ['szmin=10', ['1a', '3a', '4a']], // 2a states no size
    ['op=x', ['3a']],
    ['type=flexapt', ['3a']],
    ['type=oakapt', ['3a']], // older links
    ['type=share&type=apartment', ['1a', '1b', '2a', '4a']],
    ['rc=dorm', ['2a']],
    ['struct=none', ['3a']],
    ['age=5', ['3a']],
    ['age=5&ageu=1', ['2a', '3a']],
    ['am=aircon', ['1a', '1b', '2a']],
    ['am=aircon&am=desk', ['1a', '2a']],
    ['am=no-such-amenity', ['1a', '1b', '2a', '3a', '4a']],
    ['by=2027-01-31', ['1a', '1b', '2a']],
    ['by=2027-01-31&byu=1', ['1a', '1b', '2a', '3a']],
    ['by=2027-02-31', ['1a', '1b', '2a', '3a', '4a']], // not a date
  ])('%s', (q, expected) => expect(sorted(q)).toEqual(expected));
});

describe('order', () => {
  const buildings = (q: string) => search(index, query(q)).groups.map((g) => g.prop.id);
  test.each([
    ['', [1, 4, 3, 2]],
    ['sort=nonsense', [1, 4, 3, 2]],
    ['sort=newest', [4, 2, 1, 3]], // 1 and 3 have nothing new, so by price
    ['sort=walk', [4, 1, 2, 3]],
    ['sort=size', [4, 3, 1, 2]],
    ['sort=available', [1, 2, 4, 3]],
  ])('%s', (q, expected) => expect(buildings(q)).toEqual(expected));

  test('rooms free now come before rooms free soon, then full ones', () => {
    expect(rooms('area=tokyo/shibuya-meguro/shibuya&status=all')).toEqual(['1a', '1b', '1c']);
  });
});

test('a room counts as new for a week', () => {
  const since = '2026-12-30T09:00:00+00:00';
  expect(isNew(since, since)).toBe(true);
  expect(isNew(since, '2027-01-06T08:59:59+00:00')).toBe(true);
  expect(isNew(since, '2027-01-06T09:00:00+00:00')).toBe(false);
  expect(isNew(undefined, since)).toBe(false);
});
