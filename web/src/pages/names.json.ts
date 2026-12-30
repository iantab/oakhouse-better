// names.json: every station, area and building by name, for the home page's search box (lib/names.ts).
import { getData } from '../lib/data';
import { categoryLabel, OPERATORS } from '../lib/filter';
import { plural } from '../lib/format';
import { buildingUrl } from '../lib/listing';
import type { NameEntry } from '../lib/names';
import { listedStations } from '../lib/stations';
import type { AreaNode } from '../lib/types';

export function GET() {
  const { index, areas, lines, stations } = getData();
  const lineNames = new Map(lines.map((l) => [l.id, l.name]));
  const jaNames = new Map(stations.map((s) => [s.id, s.name_ja]));

  const stationEntries = listedStations(index)
    .sort((a, b) => b.units - a.units)
    .map(({ name, ids, lines, units }): NameEntry => {
      const on = [...new Set([...lines].flatMap((id) => lineNames.get(id) ?? []))];
      const lineList = on.length > 2 ? `${on.slice(0, 2).join(', ')} and ${on.length - 2} more` : on.join(', ');
      const detail = [lineList, `${plural(units, 'room')} nearby`].filter(Boolean).join(' · ');
      return ['station', name, detail, `conditions/?st=${ids.join('.')}`, ids.map((id) => jaNames.get(id)).find(Boolean) ?? undefined];
    });

  const areaEntries = (nodes: AreaNode[], parents: AreaNode[] = []): NameEntry[] =>
    nodes.flatMap((a) => {
      const path = [...parents, a].map((n) => n.slug).join('/');
      const detail = [parents[0]?.name, plural(a.units, 'room')].filter(Boolean).join(' · ');
      return [['area', a.name, detail, `conditions/?area=${path}`], ...areaEntries(a.children, [...parents, a])] as NameEntry[];
    });

  const buildingEntries = index.properties
    .map((p): NameEntry => ['building', p.n, [categoryLabel(p.c), p.w, OPERATORS[p.o].name].filter(Boolean).join(' · '), buildingUrl('', p)])
    .sort((a, b) => a[1].localeCompare(b[1]));

  return Response.json([...stationEntries, ...areaEntries(areas), ...buildingEntries]);
}
