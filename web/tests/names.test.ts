import { describe, expect, it } from 'vitest';
import { plain, searchNames, type NameEntry } from '../src/lib/names';

const all: NameEntry[] = [
  ['station', 'Shinjuku', '', 'st/1', '新宿'],
  ['station', 'Shinjuku-sanchome', '', 'st/2', '新宿三丁目'],
  ['station', 'Nishi-Shinjuku', '', 'st/3', '西新宿'],
  ['station', 'Kichijōji', '', 'st/4', '吉祥寺'],
  ['station', 'Asagaya', '', 'st/5', '阿佐ケ谷'],
  ['area', 'Shinjuku', '', 'area/1'],
  ['area', 'Suginami', '', 'area/2'],
  ['building', 'Apartment near Kichijoji Station (Musashino)', '', 'b/1'],
  ['building', 'OAK APARTMENT KAMI IGUSA', '', 'b/2'],
  ['building', 'SA263 SA-Closterpador Funabashi 1', '', 'b/3'],
  ['building', 'Oak Kichijoji 3', '', 'b/4'],
];
/** The paths found for each kind, in order. */
const find = (text: string) => Object.fromEntries(searchNames(all, text).map((m) => [m.kind, m.entries.map((e) => e[3])]));

describe('plain', () => {
  it.each([
    ['Kichijōji', 'kichijoji'],
    ['Shin-Koenji (Suginami)', 'shin koenji suginami'],
    ['　ＳＡ２６３ ', 'sa263'],
    ['阿佐ヶ谷', '阿佐ケ谷'],
    [' - ', ''],
  ])('%s', (from, to) => expect(plain(from)).toBe(to));
});

describe('searchNames', () => {
  it('puts the exact name first, then names that start with it, then the rest', () => {
    expect(find('shinjuku').station).toEqual(['st/1', 'st/2', 'st/3']);
  });
  it('finds names without accents, spaces or hyphens', () => {
    expect(find('kichijoji').station).toEqual(['st/4']);
    expect(find('KICHIJŌJI').station).toEqual(['st/4']);
    expect(find('kamiigusa').building).toEqual(['b/2']);
    expect(find('nishi shinjuku').station).toEqual(['st/3']);
  });
  it('finds stations by their Japanese name', () => {
    expect(find('新宿').station).toEqual(['st/1', 'st/2', 'st/3']);
    expect(find('吉祥寺駅')).toEqual({ station: ['st/4'] });
    expect(find('阿佐ヶ谷').station).toEqual(['st/5']);
  });
  it('ignores "station" after a station and "ward" or "-ku" after an area', () => {
    expect(find('Kichijoji Station')).toEqual({ station: ['st/4'], building: ['b/1'] });
    expect(find('shinjuku-ku')).toEqual({ area: ['area/1'] });
    expect(find('Suginami ward')).toEqual({ area: ['area/2'] });
  });
  it('matches every word, in any order', () => {
    expect(find('kichijoji oak')).toEqual({ building: ['b/4'] });
    expect(find('sa263')).toEqual({ building: ['b/3'] });
    expect(find('oak shibuya')).toEqual({});
  });
  it('lists the kind with the closest match first', () => {
    expect(searchNames(all, 'oak').map((m) => m.kind)).toEqual(['building']);
    expect(searchNames(all, 'kichijoji').map((m) => m.kind)).toEqual(['station', 'building']);
  });
  it('shows a few and counts them all', () => {
    expect(searchNames(all, 'shinjuku', 2)[0]).toMatchObject({ kind: 'station', total: 3, entries: [all[0], all[1]] });
  });
  it('finds nothing for blank or meaningless text', () => {
    expect(find('  ')).toEqual({});
    expect(find('zzz')).toEqual({});
    expect(find('station')).not.toHaveProperty('station');
  });
});
