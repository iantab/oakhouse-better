// Keeps a filter <form> in sync with the URL query string.
import { clearFacets } from './facets';
import { DEFAULT_AVAIL, DEFAULT_SORT, parseQuery } from './filter';
import type { Translator } from './i18n';

/** Location picks from step 1, carried through the conditions and results forms as hidden inputs. */
const CARRIED = ['area', 'st', 'line'];

/** "?a=b" for a link or the address bar, "" when there are no params (URLSearchParams.size needs Safari 17). */
export function queryString(params: URLSearchParams) {
  const s = params.toString();
  return s && `?${s}`;
}

/** The step-1 page that made these picks (area, or line & station), with the whole search in its address so
 *  it can tick the current picks and pass the other filters on (see setupPicker). */
export function pickerUrl(home: string, params: URLSearchParams) {
  const search = new URLSearchParams(params);
  search.delete('page');
  return `${home}search/${params.has('line') || params.has('st') ? 'line' : 'area'}/${queryString(search)}`;
}

/**
 * What both step-1 pickers share: keep the page's address in step with the ticked boxes (so Back finds them
 * again), and send them on to the conditions page together with the filters the picker was opened with.
 * `fields` are the picker's own params; `picks` lists what is ticked now. Returns the function to call
 * whenever that changes.
 */
export function setupPicker(form: HTMLFormElement, home: string, fields: string[], picks: () => [name: string, value: string][]) {
  const others = new URLSearchParams(location.search);
  for (const name of [...fields, 'page']) others.delete(name);
  const query = () => queryString(new URLSearchParams([...picks(), ...others]));
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    location.href = `${home}conditions/${query()}`;
  });
  return () => history.replaceState(null, '', location.pathname + query());
}

/** Point the List | Map switch (ViewSwitch.astro) and other links to the other view at the same search. */
export function syncViewSwitch(params: URLSearchParams) {
  const search = new URLSearchParams(params);
  search.delete('page');
  for (const link of document.querySelectorAll<HTMLAnchorElement>('a[data-view-link]')) link.search = search.toString();
}

/** Prefill inputs from `params` and carry the area/station/line picks along as hidden inputs. */
export function syncFormFromUrl(form: HTMLFormElement, params: URLSearchParams) {
  // A greyed-out box ticked from the URL would be disabled, and FormData would drop it
  clearFacets(form);
  const q = parseQuery(params);
  const avail: string[] = q.avail; // applies the default + old status=all links
  for (const el of form.querySelectorAll<HTMLInputElement | HTMLSelectElement>('input[name], select[name]')) {
    const values = params.getAll(el.name).flatMap((v) => v.split(','));
    if (el instanceof HTMLSelectElement) {
      el.value = values[0] ?? [...el.options].find((o) => o.defaultSelected)?.value ?? '';
    } else if (el.name === 'avail') {
      el.checked = avail.includes(el.value);
    } else if (el.name === 'type') {
      el.checked = q.types.includes(el.value); // maps old type values (oakapt → flexapt)
    } else if (el.type === 'checkbox') {
      el.checked = values.includes(el.value);
    } else if (el.type === 'hidden' || el.type === 'date') {
      el.value = values[0] ?? '';
    }
  }
  // Open collapsed filter groups that contain a ticked box
  for (const d of form.querySelectorAll('details')) {
    if (d.querySelector('input:checked')) d.open = true;
  }
  const carry = form.querySelector<HTMLElement>('[data-carry]');
  if (!carry) return;
  carry.replaceChildren();
  for (const name of CARRIED) {
    for (const value of params.getAll(name)) {
      const input = document.createElement('input');
      input.type = 'hidden';
      input.name = name;
      input.value = value;
      carry.append(input);
    }
  }
}

/** The form's current values as query params, dropping empty values and defaults. */
export function formToParams(form: HTMLFormElement): URLSearchParams {
  const params = new URLSearchParams();
  for (const [name, value] of new FormData(form)) {
    if (typeof value !== 'string' || value === '') continue;
    if (name === 'sort' && value === DEFAULT_SORT) continue;
    params.append(name, value);
  }
  const avail = params.getAll('avail');
  if (avail.length === DEFAULT_AVAIL.length && DEFAULT_AVAIL.every((v) => avail.includes(v))) params.delete('avail');
  return params;
}

/** Stop the last ticked box of a checkbox group (e.g. availability) from being unticked. */
function keepOneChecked(form: HTMLFormElement, name: string) {
  // Capture phase, so the page's own change handlers already see the corrected state.
  form.addEventListener(
    'change',
    (e) => {
      const box = e.target as HTMLInputElement;
      if (box.name !== name || box.checked) return;
      if (!form.querySelector(`input[name="${name}"]:checked`)) box.checked = true;
    },
    true,
  );
}

/**
 * What every filter form shares (conditions, and the results and map sidebars): prefill from `params`,
 * keep one availability box ticked, and on narrow screens let the "Filters" button (#filter-toggle) open
 * the sidebar (#filters). Returns a function that closes the sidebar again.
 */
export function setupFilterForm(form: HTMLFormElement, params: URLSearchParams) {
  syncFormFromUrl(form, params);
  keepOneChecked(form, 'avail');
  const toggle = document.getElementById('filter-toggle');
  const panel = document.getElementById('filters');
  const setOpen = (open: boolean) => {
    panel?.classList.toggle('open', open);
    toggle?.setAttribute('aria-expanded', String(open));
  };
  toggle?.addEventListener('click', () => setOpen(!panel?.classList.contains('open')));
  return () => setOpen(false);
}

/** Names for the ids in a search's address: lines by id, areas by path (see locationNames in data.ts). */
export interface LocationNames {
  lines: Record<string, string>;
  areas: Record<string, string>;
}

/** Human summary of the carried location picks, e.g. "2 areas" / "Yamanote Line · 3 stations". */
export function describeLocation(params: URLSearchParams, names: LocationNames, t: Translator) {
  const parts: string[] = [];
  const list = (texts: string[]) => texts.join(t('join.comma'));
  const areas = params.getAll('area');
  if (areas.length) parts.push(areas.length <= 3 ? list(areas.map((a) => names.areas[a] ?? a)) : t.count(areas.length, 'area'));
  const lines = params.getAll('line');
  if (lines.length) parts.push(lines.length <= 2 ? list(lines.map((l) => names.lines[l] ?? l)) : t.count(lines.length, 'line'));
  const st = params.getAll('st');
  if (st.length) parts.push(t.count(st.length, 'station'));
  return parts.join(' · ') || t('location.anywhere');
}
