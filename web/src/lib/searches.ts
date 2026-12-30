// Saved searches, kept in the visitor's own browser. The results page saves them and marks what is new since the last
// visit; the home page lists them (SavedSearches.astro).
import { parseQuery, search, type Group } from './filter';
import { queryString } from './form';
import type { Lang } from './i18n';
import { storedList } from './stored';
import type { SearchIndex } from './types';

export interface SavedSearch {
  /** The search as a query string ("?area=tokyo&rmax=60000"). */
  query: string;
  /** What it looks for, in words. */
  name: string;
  /** The language of `name`; English when missing. */
  lang?: Lang;
  /** `updated` of the listings it was last opened with, and of those before that. Rooms that became free after `before`
   *  are new to the visitor; keeping both leaves them marked until there are newer listings. */
  seen: string;
  before: string;
}

const store = storedList('searches', (s): s is SavedSearch => {
  const { query, name, seen, before } = (s ?? {}) as SavedSearch;
  return [query, name, seen, before].every((v) => typeof v === 'string');
});
export const savedSearches = store.get;

/** These don't change which rooms a search finds, so they don't make it another search. */
const PRESENTATION = ['sort', 'page', 'stay'];
function identity(params: URLSearchParams) {
  const own = [...params].filter(([name]) => !PRESENTATION.includes(name));
  return own.map((pair) => pair.join('=')).sort().join('&');
}
const paramsOf = (s: SavedSearch) => new URLSearchParams(s.query);

/** The saved search that finds the same rooms as these params, if there is one. */
export const findSearch = (params: URLSearchParams) => savedSearches().find((s) => identity(paramsOf(s)) === identity(params));

export function saveSearch(params: URLSearchParams, name: string, lang: Lang, updated: string) {
  const own = new URLSearchParams(params);
  own.delete('page');
  restoreSearch({ query: queryString(own), name, lang, seen: updated, before: updated });
}

export const removeSearch = (search: SavedSearch) => store.set(savedSearches().filter((s) => s.query !== search.query));

/** Put a removed search back. */
export function restoreSearch(search: SavedSearch) {
  if (!findSearch(paramsOf(search))) store.set([...savedSearches(), search]);
}

/** Note that a saved search was opened with listings from `updated`. Returns the search as it is now. */
export function openSearch(params: URLSearchParams, updated: string): SavedSearch | undefined {
  const found = findSearch(params);
  if (!found || updated <= found.seen) return found; // times are ISO, so they compare as text
  const opened = { ...found, seen: updated, before: found.seen };
  store.set(savedSearches().map((s) => (s.query === found.query ? opened : s)));
  return opened;
}

/** How many of these rooms became free after `since`. */
export const newRooms = (groups: Group[], since: string) =>
  groups.reduce((n, g) => n + g.units.filter((u) => u.fs != null && u.fs > since).length, 0);

/** Rooms a saved search finds now, and how many of them became free since it was last opened. */
export function searchNews(s: SavedSearch, index: SearchIndex) {
  const { groups, unitCount } = search(index, parseQuery(paramsOf(s)));
  return { rooms: unitCount, fresh: newRooms(groups, s.seen) };
}

/** Call `changed` when another tab changes the saved searches, or the Back button brings back an older page. */
export function followSearches(changed: () => void) {
  window.addEventListener('storage', (e) => {
    if (e.key === store.key || e.key === null) changed();
  });
  window.addEventListener('pageshow', (e) => {
    if (e.persisted) changed();
  });
}
