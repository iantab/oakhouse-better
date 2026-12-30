import { expect, test } from 'vitest';
import { floorLabel } from '../src/lib/format';

test('floors', () => {
  expect([3, 1, -1, 0, null, undefined].map(floorLabel)).toEqual(['3F', '1F', 'B1F', '—', '—', '—']);
});
