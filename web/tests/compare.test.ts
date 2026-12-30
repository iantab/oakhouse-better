import { expect, test } from 'vitest';
import { bestOf, findRooms } from '../src/lib/compare';
import { index } from './sample';

test('finds saved rooms in the order they were saved, and says which are gone', () => {
  const { rooms, gone } = findRooms(index, ['4:4a', '1:1b', '9:x', '1:4a', '4:4a']);
  expect(rooms.map((r) => [r.p.id, r.u.u])).toEqual([[4, '4a'], [1, '1b']]);
  expect(gone).toEqual(['9:x', '1:4a']);
});

test('the best values, when there is a difference to point out', () => {
  expect(bestOf([3, 1, null, 1], 'low')).toEqual(new Set([1, 3]));
  expect(bestOf([3, 1, undefined], 'high')).toEqual(new Set([0]));
  expect(bestOf([2, 2], 'low')).toEqual(new Set());
  expect(bestOf([2, null], 'low')).toEqual(new Set());
  expect(bestOf([], 'low')).toEqual(new Set());
});
