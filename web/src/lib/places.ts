// Japanese names of the places in the listings. The search index only has English ones; the browser gets the
// Japanese from ja/places.json, and only on Japanese pages.
import { operatorUrl } from './i18n';
import type { AreaNode, SearchIndex, Station } from './types';

export interface PlaceNames {
  /** By area path ("tokyo/shibuya-meguro-setagaya/shibuya"). */
  areas: Record<string, string>;
  /** By map id. */
  stations: Record<string, string>;
}

/** Call `fn` for every prefecture, region and ward or city, with its path. */
export function eachArea(nodes: AreaNode[], fn: (area: AreaNode, path: string) => void, parent = '') {
  for (const area of nodes) {
    const path = parent + area.slug;
    fn(area, path);
    eachArea(area.children, fn, `${path}/`);
  }
}

/** The Japanese names of the places that `index` mentions. */
export function placeNames(index: SearchIndex, areas: AreaNode[], stations: Station[]): PlaceNames {
  const used = new Set(index.properties.flatMap((p) => p.st.flatMap(([, , , ids]) => ids)));
  const names: PlaceNames = { areas: {}, stations: {} };
  eachArea(areas, (a, path) => {
    if (a.name_ja) names.areas[path] = a.name_ja;
  });
  for (const s of stations) if (s.name_ja && used.has(s.id)) names.stations[s.id] = s.name_ja.replace(/駅$/, ''); // the pages add it
  return names;
}

/** Put the Japanese names in a search index, and point its links at the operators' Japanese pages. */
export function toJapanese(index: SearchIndex, names: PlaceNames): SearchIndex {
  return {
    ...index,
    properties: index.properties.map((p) => ({
      ...p,
      w: names.areas[p.a.join('/')] ?? p.w,
      ...(p.h ? { h: operatorUrl(p.h, 'ja') } : {}),
      st: p.st.map(([name, walk, lines, ids]) => [ids.map((id) => names.stations[id]).find(Boolean) ?? name, walk, lines, ids]),
    })),
    units: index.units.map((u) => ({ ...u, l: operatorUrl(u.l, 'ja') })),
  };
}
