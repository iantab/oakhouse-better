// Counts next to the filter options: how many rooms each option would give, given everything else picked.
// One pass over the rooms. A room that fails no filter group counts for every option it matches; a room
// that fails exactly one group counts only for that group's options (picking one could bring it in).
import { eachCandidate, FILTERS, type Query } from './filter';
import { num } from './format';
import type { Translator } from './i18n';
import type { SearchIndex } from './types';

export interface Facets {
  /** Rooms and buildings matching the whole query (the same as search()). */
  rooms: number;
  properties: number;
  /** Rooms per option, keyed by facetKey(field, value). Options with nothing to count are left out. */
  counts: Map<string, number>;
}

export const facetKey = (field: string, value: string) => `${field}=${value}`;

export function facetCounts(index: SearchIndex, q: Query, options: [field: string, value: string][]): Facets {
  const criteria = FILTERS.map((f) => f.criterion(q, index));
  // Each group's options, with the criterion picking that option would give
  const byFilter = FILTERS.map((f) =>
    options.flatMap(([field, value]) => {
      if (!f.fields.includes(field)) return [];
      const crit = f.option(field, value, q, index);
      return crit === null ? [] : [{ key: facetKey(field, value), crit, n: 0 }];
    }),
  );
  let rooms = 0;
  const properties = new Set<number>();
  eachCandidate(index, q, (c) => {
    let failed = -1;
    for (let i = 0; i < FILTERS.length; i++) {
      if (FILTERS[i].test(c, criteria[i])) continue;
      if (failed >= 0) return; // fails two groups: no single option brings it in
      failed = i;
    }
    if (failed < 0) {
      rooms++;
      properties.add(c.p.id);
    }
    for (let i = 0; i < FILTERS.length; i++) {
      if (failed >= 0 && (i !== failed || FILTERS[i].narrowing)) continue;
      for (const o of byFilter[i]) if (FILTERS[i].test(c, o.crit)) o.n++;
    }
  });
  return { rooms, properties: properties.size, counts: new Map(byFilter.flat().map((o) => [o.key, o.n])) };
}

// ------------------------------------------------------------------------------------ the form

const formOptions = new WeakMap<HTMLFormElement, [string, string][]>();

/** Every checkbox and dropdown option of a filter form, as [field, value]. */
function optionsOf(form: HTMLFormElement): [string, string][] {
  let list = formOptions.get(form);
  if (!list) {
    list = [
      ...[...form.querySelectorAll<HTMLInputElement>('input[type="checkbox"][name]')].map((b): [string, string] => [b.name, b.value]),
      ...[...form.querySelectorAll<HTMLSelectElement>('select[name]')].flatMap((s) =>
        [...s.options].filter((o) => o.value !== '').map((o): [string, string] => [s.name, o.value]),
      ),
    ];
    formOptions.set(form, list);
  }
  return list;
}

/** Re-enable the options showFacets() greyed out (before ticking boxes from a URL: FormData skips disabled ones). */
export function clearFacets(form: HTMLFormElement) {
  for (const el of form.querySelectorAll<HTMLInputElement | HTMLOptionElement>('[data-dead]')) {
    el.disabled = false;
    el.removeAttribute('data-dead');
    if (el instanceof HTMLInputElement) el.closest('label')?.removeAttribute('title');
  }
}

/**
 * Count the form's options for `q` and show the counts: each checkbox label's [data-count] gets its number,
 * and unticked boxes and unselected dropdown options with no rooms are greyed out. Ticked boxes and the
 * current dropdown values stay usable, so the user can always back out. Returns the counts.
 */
export function showFacets(form: HTMLFormElement, index: SearchIndex, q: Query, t: Translator): Facets {
  const facets = facetCounts(index, q, optionsOf(form));
  clearFacets(form);
  const dead = (el: HTMLInputElement | HTMLOptionElement) => {
    el.disabled = true;
    el.setAttribute('data-dead', '');
    if (el instanceof HTMLInputElement) el.closest('label')?.setAttribute('title', t('filters.noMatch'));
  };
  for (const box of form.querySelectorAll<HTMLInputElement>('input[type="checkbox"][name]')) {
    const n = facets.counts.get(facetKey(box.name, box.value));
    const out = box.closest('label')?.querySelector('[data-count]');
    if (out) out.textContent = n == null ? '' : num(n);
    if (n === 0 && !box.checked) dead(box);
  }
  for (const sel of form.querySelectorAll<HTMLSelectElement>('select[name]')) {
    for (const opt of sel.options) {
      if (opt.value !== sel.value && facets.counts.get(facetKey(sel.name, opt.value)) === 0) dead(opt);
    }
  }
  return facets;
}
