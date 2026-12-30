import { describe, expect, test } from 'vitest';
import { stayCost, unitCost } from '../src/lib/cost';
import { search } from '../src/lib/filter';
import type { SearchIndex } from '../src/lib/types';
import { index, query } from './sample';

describe('the cost of a stay', () => {
  test('flexible lease: the contract fee once, then every month', () => {
    expect(stayCost({ monthly: 60000, fee: 50000 }, 6)).toEqual({ upfront: 110000, total: 410000, partial: false });
  });
  test('a fee for moving out is paid at the end', () => {
    expect(stayCost({ monthly: 60000, fee: 30000, moveOut: 55000 }, 1)).toEqual({ upfront: 90000, total: 145000, partial: false });
  });
  test('standard lease: the estimate already has the first month', () => {
    expect(stayCost({ monthly: 78000, initial: 413700 }, 12)).toEqual({ upfront: 413700, total: 413700 + 11 * 78000, partial: false });
  });
  test('no fees stated: only the monthly cost, and it says so', () => {
    expect(stayCost({ monthly: 60000 }, 2)).toEqual({ upfront: 60000, total: 120000, partial: true });
    expect(stayCost({ monthly: 60000, fee: 0 }, 2)).toEqual({ upfront: 60000, total: 120000, partial: false });
  });
  test('no price, no cost', () => expect(stayCost({ monthly: null, fee: 50000 }, 2)).toBeNull());
});

describe('length of stay in a search', () => {
  /** The sample index, with a cheap room that has high fees. */
  const priced: SearchIndex = { ...index, units: index.units.map((u) => ({ ...u, fe: u.u === '1b' ? 100000 : 0 })) };
  const order = (q: string) => search(priced, query(q)).groups.map((g) => g.prop.id);

  test('only the lengths on offer count, so the form can show the same one', () => {
    expect(query('stay=6').stay).toBe(6);
    expect(['stay=7', 'stay=-1', 'stay=x', ''].map((q) => query(q).stay)).toEqual([null, null, null, null]);
  });
  test('sorting by total cost needs a length of stay', () => {
    expect(query('sort=total').sort).toBe('price');
    expect(query('sort=total&stay=1').sort).toBe('total');
  });
  test('fees weigh less the longer the stay', () => {
    expect(order('')).toEqual([1, 4, 3, 2]); // 45,000 a month is cheapest
    expect(order('sort=total&stay=1')).toEqual([4, 1, 3, 2]); // 55,000 beats 60,000 (room 1a) and 145,000 (1b)
    expect(order('sort=total&stay=24')).toEqual([1, 4, 3, 2]); // by now 45,000 a month wins again
  });
  test('uses the monthly total, the fee and the building\'s moving-out fee', () => {
    const [p, u] = [{ ...index.properties[0], mo: 55000 }, { ...index.units[0], fe: 30000 }];
    expect(unitCost(p, u, 3)?.total).toBe(30000 + 3 * 60000 + 55000);
  });
});
