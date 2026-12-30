// A search in words: the line under the results heading and the names of saved searches.
import { DEFAULT_AVAIL, OPERATORS, RC_LABELS, STRUCT_LABELS, TYPE_LABELS, type Query } from './filter';
import type { LocationNames } from './form';
import { yen } from './format';
import type { Text, Translator } from './i18n';
import type { Status } from './types';

const AVAILABILITY: Record<string, Text> = {
  a: 'search.available',
  s: 'search.soon',
  f: 'search.full',
  as: 'search.availableSoon',
  af: 'search.availableFull',
  sf: 'search.soonFull',
  asf: 'search.all',
};
export const describeAvailability = (avail: Status[], t: Translator) =>
  t(AVAILABILITY[(['a', 's', 'f'] as const).filter((s) => avail.includes(s)).join('')]);

/** "¥40,000–¥60,000", "up to 20 m²"… */
function range(min: number | null, max: number | null, show: (n: number) => string, t: Translator) {
  if (min != null && max != null) return [`${show(min)}–${show(max)}`];
  return min != null ? [t('search.from', { value: show(min) })] : max != null ? [t('search.upTo', { value: show(max) })] : [];
}

/** The filters that are set, apart from the location and availability. */
export function describeFilters(q: Query, amenityLabels: Record<string, string>, t: Translator): string[] {
  /** Values without a label (from an old or edited address) are shown as they are. */
  const word = (value: string, label: Text | undefined) => (label ? t(label) : value);
  const anyOf = (values: string[], label: (v: string) => Text | undefined) =>
    values.length ? [values.map((v) => word(v, label(v))).join(t('join.or'))] : [];
  return [
    ...(q.by ? [t('search.freeBy', { date: q.by })] : []),
    ...range(q.rmin, q.rmax, yen, t),
    ...range(q.szmin, q.szmax, (n) => `${n} m²`, t),
    ...(q.walk ? [t('search.walk', { n: q.walk })] : []),
    ...anyOf(q.ops, (o) => OPERATORS[o as keyof typeof OPERATORS]?.name),
    ...anyOf(q.types, (v) => TYPE_LABELS[v]),
    ...anyOf(q.rc, (v) => RC_LABELS[v]),
    ...anyOf(q.struct, (v) => (v === 'none' ? 'search.structureUnknown' : STRUCT_LABELS[v])),
    ...(q.age != null ? [q.age === 0 ? t('search.newBuilding') : t('search.builtWithin', { n: q.age })] : []),
    ...q.am.map((k) => amenityLabels[k] ?? k),
  ];
}

/** What describeSearch() needs to know, as search-names.json has it. */
export interface SearchNames extends LocationNames {
  amenities: Record<string, string>;
}

/** Name for a saved search: "Shibuya, Meguro · up to ¥60,000 · Private room". */
export function describeSearch(location: string, q: Query, amenityLabels: Record<string, string>, t: Translator) {
  const usual = q.avail.length === DEFAULT_AVAIL.length && DEFAULT_AVAIL.every((s) => q.avail.includes(s));
  return [location, ...(usual ? [] : [describeAvailability(q.avail, t)]), ...describeFilters(q, amenityLabels, t)].join(' · ');
}
