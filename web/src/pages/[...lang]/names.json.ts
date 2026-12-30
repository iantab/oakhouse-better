// names.json: every station, area and building by name, for the home page's search box (lib/names.ts). In both
// languages: names are shown in the page's own, and can be typed in the other one too.
import type { APIRoute } from 'astro';
import { getData } from '../../lib/data';
import { categoryLabel, OPERATORS } from '../../lib/filter';
import { bothLanguages, translator } from '../../lib/i18n';
import { buildingUrl } from '../../lib/listing';
import type { NameEntry } from '../../lib/names';
import { eachArea } from '../../lib/places';
import { listedStations } from '../../lib/stations';
import type { AreaNode } from '../../lib/types';

export const getStaticPaths = bothLanguages;

export const GET: APIRoute = ({ params }) => {
  const t = translator(params.lang);
  const { index, areas, lines } = getData(t.lang);
  const others = getData(t.lang === 'ja' ? 'en' : 'ja');
  const lineNames = new Map(lines.map((l) => [l.id, l.name]));
  const prefectures = new Map(areas.map((a) => [a.slug, a.name]));
  const otherStations = new Map(others.stations.map((s) => [s.id, s.name]));
  const otherAreas = new Map<string, string>();
  eachArea(others.areas, (a, path) => otherAreas.set(path, a.name));
  /** The name in the other language, when it has one of its own. */
  const alsoCalled = (name: string, other: string | undefined) => (other && other !== name ? [other] : []) as [string?];
  /** "Shibuya, Tokyo", or "東京都渋谷区" */
  const address = (place?: string, prefecture?: string) => {
    const parts = [...new Set([place, prefecture])].filter(Boolean);
    return t.lang === 'ja' ? parts.reverse().join('') : parts.join(', ');
  };

  const stationEntries = listedStations(index)
    .sort((a, b) => b.units - a.units)
    .map(({ name, ids, lines, nearest, units }): NameEntry => {
      const on = [...new Set([...lines].flatMap((id) => lineNames.get(id) ?? []))];
      const lineList = on.length > 2 ? t('names.moreLines', { lines: on.slice(0, 2).join(t('join.comma')), n: on.length - 2 }) : on.join(t('join.comma'));
      // There's an Omiya near Tokyo and one in Kyoto
      const place = nearest && address(nearest.w ?? undefined, prefectures.get(nearest.a[0]));
      const detail = [place && t('names.near', { place }), lineList, t('names.roomsNearby', { rooms: t.count(units, 'room') })].filter(Boolean).join(' · ');
      return ['station', name, detail, `conditions/?st=${ids.join('.')}`, ...alsoCalled(name, ids.map((id) => otherStations.get(id)).find(Boolean))];
    });

  const areaEntries = (nodes: AreaNode[], parents: AreaNode[] = []): NameEntry[] =>
    nodes.filter((a) => a.units).flatMap((a) => {
      const path = [...parents, a].map((n) => n.slug).join('/');
      const detail = [parents[0]?.name, t.count(a.units, 'room')].filter(Boolean).join(' · ');
      const entry: NameEntry = ['area', a.name, detail, `conditions/?area=${path}`, ...alsoCalled(a.name, otherAreas.get(path))];
      return [entry, ...areaEntries(a.children, [...parents, a])];
    });

  // A building without rooms has no page
  const withRooms = new Set(index.units.map((u) => u.p));
  const buildingEntries = index.properties
    .filter((p) => withRooms.has(p.id))
    .map((p): NameEntry => ['building', p.n, [categoryLabel(p.c, t), p.w, t(OPERATORS[p.o].name)].filter(Boolean).join(' · '), buildingUrl('', p)])
    .sort((a, b) => a[1].localeCompare(b[1]));

  return Response.json([...stationEntries, ...areaEntries(areas), ...buildingEntries]);
};
