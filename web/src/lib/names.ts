// Search by name on the home page: stations, areas and buildings, from names.json (made at build time by
// pages/names.json.ts).

export type NameKind = 'station' | 'area' | 'building';

/** A place that can be searched for: what it is, its name, a line about it, where it leads (under the site's
 *  pages) and its name in the site's other language. */
export type NameEntry = [kind: NameKind, name: string, detail: string, path: string, other?: string];

/** Words people add that aren't part of the name itself. */
const SUFFIX: Partial<Record<NameKind, RegExp>> = {
  station: / (station|eki)$|駅$/,
  area: / (ku|shi|ken|ward|city|prefecture)$/,
};

/** Lower case with single spaces, without accents (Kichijōji) or punctuation (Shin-Koenji). */
export const plain = (s: string) =>
  s.normalize('NFKD').replace(/\p{M}/gu, '').replace(/ヶ/g, 'ケ').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

const joined = (s: string) => s.replaceAll(' ', '');

/** How well a name matches what was typed (both plain): 0 is best, undefined not at all. */
function rank(name: string, typed: string): number | undefined {
  // Compared without spaces too: "kamiigusa" finds Kami-Igusa
  const whole = joined(name);
  const wanted = joined(typed);
  if (whole === wanted) return 0;
  if (whole.startsWith(wanted)) return 1;
  const words = name.split(' ');
  if (typed.split(' ').every((t) => words.some((w) => w.startsWith(t)))) return 2;
  // Two letters turn up inside too many names, but two Japanese characters are a name
  return (wanted.length > 2 || /[^a-z\d]/.test(wanted)) && whole.includes(wanted) ? 3 : undefined;
}

export interface NameMatches {
  kind: NameKind;
  /** The best ones first. */
  entries: NameEntry[];
  /** How many match in all. */
  total: number;
}

/** What matches the typed text, by kind, the kind with the closest match first. */
export function searchNames(all: NameEntry[], text: string, limit = 6): NameMatches[] {
  const typed = plain(text);
  if (!typed) return [];
  const found = new Map<NameKind, { entry: NameEntry; rank: number }[]>();
  for (const entry of all) {
    const [kind, name, , , other] = entry;
    const wanted = (SUFFIX[kind] && typed.replace(SUFFIX[kind], '')) || typed;
    const ranks = [name, other].map((n) => (n ? rank(plain(n), wanted) : undefined)).filter((r) => r != null);
    if (ranks.length) found.set(kind, [...(found.get(kind) ?? []), { entry, rank: Math.min(...ranks) }]);
  }
  return [...found]
    .map(([kind, hits]) => ({ kind, hits: hits.sort((a, b) => a.rank - b.rank) }))
    .sort((a, b) => a.hits[0].rank - b.hits[0].rank)
    .map(({ kind, hits }) => ({ kind, entries: hits.slice(0, limit).map((h) => h.entry), total: hits.length }));
}
