import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it, test } from 'vitest';
import lines from '../src/data/lines.json';
import enTexts from '../src/i18n/en.json';
import jaTexts from '../src/i18n/ja.json';
import { describeLocation } from '../src/lib/form';
import { operatorUrl, translator } from '../src/lib/i18n';
import { eachArea, placeNames, toJapanese } from '../src/lib/places';
import type { AreaNode, Station } from '../src/lib/types';
import { index } from './sample';

const en = translator('en');
const jp = translator('ja');

describe('texts', () => {
  it('fills in the values', () => {
    expect(en('names.near', { place: 'Shibuya' })).toBe('Near Shibuya');
    expect(jp('names.near', { place: '渋谷区' })).toBe('渋谷区付近');
    expect(jp('footer.data', { time: 0, osm: '$&' })).toBe('データ更新：0　駅データ © $&');
  });

  it('is English on any other page', () => {
    expect([translator(undefined), translator('fr'), jp].map((t) => [t.lang, t.home])).toEqual([['en', '/'], ['en', '/'], ['ja', '/ja/']]);
  });

  it('counts', () => {
    expect([0, 1, 1204].map((n) => en.count(n, 'property'))).toEqual(['0 properties', '1 property', '1,204 properties']);
    expect([0, 1, 1204].map((n) => jp.count(n, 'property'))).toEqual(['0物件', '1物件', '1,204物件']);
  });
});

describe('the i18n files', () => {
  const english: Record<string, string> = enTexts;
  const japanese: Record<string, string> = jaTexts;
  const holes = (text: string) => [...text.matchAll(/\{\w+\}/g)].map(String).sort().join();

  it('have the same keys, in the same order', () => {
    expect(Object.keys(japanese)).toEqual(Object.keys(english).filter((key) => !key.endsWith('.one')));
  });

  it('fill in the same values', () => {
    expect(Object.keys(japanese).filter((key) => holes(japanese[key]) !== holes(english[key]))).toEqual([]);
  });

  it('have no texts that nothing uses', () => {
    const files = readdirSync('src', { recursive: true, encoding: 'utf8' }).filter((f) => /\.(ts|astro)$/.test(f));
    const source = files.map((f) => readFileSync(`src/${f}`, 'utf8')).join('\n');
    const used = (key: string) => source.includes(`'${key.replace(/^count\.(\w+)\.\w+$/, '$1')}'`);
    expect(Object.keys(english).filter((key) => !used(key))).toEqual([]);
  });
});

test.each([
  ['Air conditioner', 'エアコン'],
  ['3 times a Week', '週3回'],
  ['22,000yen', '22,000円'],
  ['50,000 yen → 0 yen', '50,000円 → 0円'],
  ['¥55,000 (tax incl.)', '55,000円（税込）'],
  ['¥50,000 Off Contract Fee Campaign', '契約料50,000円オフ'],
  ['¥20,000 Off Initial Contract Fee', '契約料20,000円オフ'],
  ['Monthly Rent ¥5,000 OFF Until the End of December', '12月末まで月額賃料5,000円オフ'],
  ['1.1 months of rent.', '賃料の1.1か月分'],
  ['2 year and 0 month', '2年'],
  ['2 year and 6 month', '2年6か月'],
  ['RC (Reinforced Concrete) 10-story building Year Built:2020/03', 'RC造 10階建て（2020年3月築）'],
  ['Wooden construction 2-story building', '木造 2階建て'],
  ['Bamboo 2-story building', 'Bamboo 2階建て'],
  ['12-story building', '12階建て'],
  ['Wooden construction', '木造'],
  ['Initial cost 20,000 yen off campaign', '初期費用20,000円オフキャンペーン'],
  ['Initial cost 0 yen campaign', '初期費用0円キャンペーン'],
  ['Subscription required EPOS Card', '加入要 EPOS Card'],
  ['Premium Desk, 2-Year Plan (Tax Included)', 'プレミアムデスク（2年・税込）'],
  ['Something new', 'Something new'],
  ['constructor', 'constructor'],
])('listing text %s', (text, japanese) => {
  expect(jp.data(text)).toBe(japanese);
  expect(en.data(text)).toBe(text);
});

test.each([
  ['https://www.oakhouse.jp/eng/house/5#902', 'https://www.oakhouse.jp/house/5#902'],
  ['https://x-house.co.jp/en/sharehouse/tokyo/city/shinagawa/xross-34/', 'https://x-house.co.jp/sharehouse/tokyo/city/shinagawa/xross-34/'],
])('operator page %s', (url, japanese) => {
  expect(operatorUrl(url, 'ja')).toBe(japanese);
  expect(operatorUrl(url, 'en')).toBe(url);
});

test('every train company in the station data has a Japanese name', () => {
  const companies = lines.flatMap((l) => l.operator ?? []);
  expect([...new Set(companies)].filter((name) => /^[\w\s.-]+$/.test(jp.data(name)))).toEqual([]);
});

describe('place names', () => {
  const area = (slug: string, name: string, name_ja: string | null, children: AreaNode[] = []) => ({ slug, name, name_ja, units: 1, properties: 1, children }) satisfies AreaNode;
  const areas = [area('tokyo', 'Tokyo', '東京都', [area('west', 'West', null, [area('nakano', 'Nakano', '中野区')])])];

  it('visits every area with its path', () => {
    const paths: string[] = [];
    eachArea(areas, (a, path) => paths.push(`${path}=${a.name}`));
    expect(paths).toEqual(['tokyo=Tokyo', 'tokyo/west=West', 'tokyo/west/nakano=Nakano']);
  });

  it('puts the Japanese names we have in the listings', () => {
    const [p] = index.properties;
    const listing = { ...p, a: ['tokyo', 'west', 'nakano'], w: 'Nakano', st: [['Nakano', 3, ['l1'], [7, 8]], ['Unknown', 5, [], []]] as typeof p.st };
    const listings = { ...index, properties: [listing, { ...p, a: ['tokyo', 'west'], w: 'West' }] };
    const stations = [{ id: 8, name: 'Nakano', name_ja: '中野' }, { id: 9, name: 'Elsewhere', name_ja: '他所' }] as Station[];
    const names = placeNames(listings, areas, stations);
    expect(names).toEqual({ areas: { tokyo: '東京都', 'tokyo/west/nakano': '中野区' }, stations: { 8: '中野' } });
    const [first, second] = toJapanese(listings, names).properties;
    expect(first).toMatchObject({ w: '中野区', st: [['中野', 3, ['l1'], [7, 8]], ['Unknown', 5, [], []]] });
    expect(second.w).toBe('West');
    expect(listing.w).toBe('Nakano'); // the English listings are left alone
  });
});

test.each([
  ['', 'Anywhere', 'すべての場所'],
  ['area=tokyo/a/koutou&area=tokyo/b/new', 'Koto, tokyo/b/new', 'Koto、tokyo/b/new'],
  ['area=1&area=2&area=3&area=4&st=5', '4 areas · 1 station', '4エリア · 1駅'],
  ['line=l1&line=gone&st=1.2&st=3', 'Yamanote Line, gone · 2 stations', 'Yamanote Line、gone · 2駅'],
])('location of ?%s', (search, english, japanese) => {
  const names = { lines: { l1: 'Yamanote Line' }, areas: { 'tokyo/a/koutou': 'Koto' } };
  expect(describeLocation(new URLSearchParams(search), names, en)).toBe(english);
  expect(describeLocation(new URLSearchParams(search), names, jp)).toBe(japanese);
});
