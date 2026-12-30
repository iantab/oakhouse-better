// A search in words: the line under the results heading and the names of saved searches.
import { DEFAULT_AVAIL, OPERATORS, RC_LABELS, STRUCT_LABELS, TYPE_LABELS, type Query } from './filter';
import { yen } from './format';

/** "Available & soon", "Available, soon & full", "Full only"… */
export function describeAvailability(avail: string[]) {
  const names = (['a', 's', 'f'] as const).filter((s) => avail.includes(s)).map((s) => ({ a: 'available', s: 'soon', f: 'full' })[s]);
  const text = names.length > 1 ? `${names.slice(0, -1).join(', ')} & ${names[names.length - 1]}` : `${names[0]} only`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "¥40,000–¥60,000", "up to 20 m²"… */
function range(min: number | null, max: number | null, show: (n: number) => string) {
  if (min != null && max != null) return [`${show(min)}–${show(max)}`];
  return min != null ? [`from ${show(min)}`] : max != null ? [`up to ${show(max)}`] : [];
}
const anyOf = (values: string[], label: (v: string) => string) => (values.length ? [values.map(label).join(' or ')] : []);

/** The filters that are set, apart from the location and availability. */
export function describeFilters(q: Query, amenityLabels: Record<string, string>): string[] {
  return [
    ...(q.by ? [`free by ${q.by}`] : []),
    ...range(q.rmin, q.rmax, yen),
    ...range(q.szmin, q.szmax, (n) => `${n} m²`),
    ...(q.walk ? [`≤ ${q.walk} min walk`] : []),
    ...anyOf(q.ops, (o) => OPERATORS[o as keyof typeof OPERATORS]?.name ?? o),
    ...anyOf(q.types, (t) => TYPE_LABELS[t] ?? t),
    ...anyOf(q.rc, (c) => RC_LABELS[c] ?? c),
    ...anyOf(q.struct, (s) => (s === 'none' ? 'structure not stated' : (STRUCT_LABELS[s] ?? s))),
    ...(q.age != null ? [q.age === 0 ? 'new building' : `built within ${q.age} years`] : []),
    ...q.am.map((k) => amenityLabels[k] ?? k),
  ];
}

/** Name for a saved search: "Shibuya, Meguro · up to ¥60,000 · Private room". */
export function describeSearch(location: string, q: Query, amenityLabels: Record<string, string>) {
  const usual = q.avail.length === DEFAULT_AVAIL.length && DEFAULT_AVAIL.every((s) => q.avail.includes(s));
  return [location, ...(usual ? [] : [describeAvailability(q.avail)]), ...describeFilters(q, amenityLabels)].join(' · ');
}
