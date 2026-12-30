// search-names.json: words for the places and amenities in a search's address, to name a saved search in this language
// (SavedSearches.astro).
import type { APIRoute } from 'astro';
import { getData, locationNames } from '../../lib/data';
import type { SearchNames } from '../../lib/describe';
import { bothLanguages, translator } from '../../lib/i18n';

export const getStaticPaths = bothLanguages;

export const GET: APIRoute = ({ params }) => {
  const { lang } = translator(params.lang);
  const amenities = Object.fromEntries(getData(lang).amenities.items.map((a) => [a.key, a.label]));
  return Response.json({ ...locationNames(lang), amenities } satisfies SearchNames);
};
