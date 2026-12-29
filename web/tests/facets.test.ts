import { describe, expect, test } from 'vitest';
import { facetCounts, facetKey } from '../src/lib/facets';
import { search } from '../src/lib/filter';
import { index, query } from './sample';

const OPTIONS: [string, string][] = [
  ['op', 'o'], ['op', 'x'], ['type', 'share'], ['type', 'flexapt'], ['rc', 'dorm'], ['struct', 'none'],
  ['avail', 'a'], ['avail', 's'], ['avail', 'f'], ['rmax', '50000'], ['rmax', '60000'], ['walk', '5'], ['szmin', '20'],
  ['age', '5'], ['am', 'aircon'], ['am', 'desk'], ['am', 'no_deposit'],
];
const QUERIES = ['', 'area=tokyo', 'op=o&rmax=60000', 'am=desk', 'am=desk&rmax=60000', 'status=all&walk=10', 'type=share&avail=s', 'op=x&rc=dorm'];

describe.each(QUERIES)('counts for "%s"', (q) => {
  const { rooms, properties, counts } = facetCounts(index, query(q), OPTIONS);

  test('the totals are the same as the search', () => {
    const found = search(index, query(q));
    expect([rooms, properties]).toEqual([found.unitCount, found.groups.length]);
  });

  test.each(OPTIONS)('%s=%s is what a search with only that option in its group finds', (field, value) => {
    // Amenities must all match, so ticking one adds to the others; every other group's options stand alone
    const params = new URLSearchParams(q);
    if (field === 'avail') params.delete('status');
    if (field !== 'am') params.delete(field);
    params.append(field, value);
    expect(counts.get(facetKey(field, value))).toBe(search(index, query(params.toString())).unitCount);
  });
});

test('"include unknown" options count only what they add', () => {
  const count = (q: string, field: string) => facetCounts(index, query(q), [[field, '1']]).counts.get(facetKey(field, '1'));
  expect(count('age=5', 'ageu')).toBe(1);
  expect(count('', 'ageu')).toBeUndefined(); // nothing to include until an age is picked
  expect(count('by=2027-01-31', 'byu')).toBe(1);
});
