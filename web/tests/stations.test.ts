import { expect, it } from 'vitest';
import { listedStations } from '../src/lib/stations';
import { search } from '../src/lib/filter';
import type { IndexProperty } from '../src/lib/types';
import { index, query } from './sample';

const near = (id: number, st: IndexProperty['st']) => ({ ...index.properties[0], id, st });
const withStations = (...properties: IndexProperty[]) => ({ ...index, properties });

it('lists stations with their lines and the rooms nearby', () => {
  expect(listedStations(index).map((s) => [s.name, s.ids, [...s.lines], s.prefecture, s.units])).toEqual([
    ['Ebisu', [103], ['yamanote', 'hibiya'], 'tokyo', 3],
    ['Kamata', [105], ['keihin'], 'tokyo', 1],
    ['Meguro', [104], ['yamanote'], 'tokyo', 1],
    ['Shibuya', [101, 102], ['yamanote'], 'tokyo', 3],
  ]);
});

it('joins the parts of a big station that listings reach from different sides', () => {
  const big = withStations(
    near(1, [['Shinjuku', 5, ['jr'], [1]]]),
    near(2, [['Shinjuku', 9, ['metro'], [2]]]),
    near(4, [['Shinjuku', 12, ['jr', 'metro'], [2, 1]]]),
  );
  const [station, ...others] = listedStations(big);
  expect(others).toEqual([]);
  expect(station).toMatchObject({ ids: [1, 2], units: 5 });
  expect([...station.lines].sort()).toEqual(['jr', 'metro']);
  // The count is what picking the station finds
  expect(search(big, query(`st=${station.ids.join('.')}&avail=a,s,f`)).unitCount).toBe(station.units);
});

it('lists a station once when listings spell it differently', () => {
  const [station, ...others] = listedStations(withStations(near(1, [['Shin-Yokohama', 5, ['jr'], [1, 2]]]), near(2, [['Shin-yokohama', 9, ['blue'], [2]]])));
  expect(others).toEqual([]);
  expect(station).toMatchObject({ name: 'Shin-Yokohama', ids: [1, 2], units: 4 });
});

it('takes the prefecture from a listing that has one', () => {
  const unplaced = { ...near(1, [['Soga', 3, ['jr'], [1]]]), a: [] };
  const placed = { ...near(2, [['Soga', 15, ['jr'], [1]]]), a: ['chiba', 'chuo'] };
  expect(listedStations(withStations(unplaced, placed))[0].prefecture).toBe('chiba');
});

it('leaves out stops that have neither a line nor an English name', () => {
  const [station, ...others] = listedStations(withStations(near(1, [['駐車場', 5, [], [1]], ['東松山', 5, ['tojo'], [2]]])));
  expect(others).toEqual([]);
  expect(station.name).toBe('東松山');
});

it('leaves out buildings without rooms', () => {
  expect(listedStations(withStations(near(99, [['Senrioka', 5, ['hankyu'], [1]]])))).toEqual([]);
});

it('keeps two stations with the same name apart', () => {
  expect(listedStations(withStations(near(1, [['Akasaka', 5, [], [1]]]), near(2, [['Akasaka', 5, [], [2]]])))).toHaveLength(2);
});

it('leaves out stations too far to walk, without a time, or not on the map', () => {
  expect(listedStations(withStations(near(1, [['Far', 21, ['jr'], [1]], ['Unknown', null, ['jr'], [2]], ['Unmapped', 3, [], []]])))).toEqual([]);
});
