import type { APIRoute } from 'astro';
import { getBuildings } from '../lib/data';

/** Every page worth finding in a search engine; the rest (404, conditions, shortlist) only make sense on the way. */
export const GET: APIRoute = ({ site }) => {
  const paths = ['', 'search/area/', 'search/line/', 'results/', 'map/', ...getBuildings().map((b) => `${b.kind}/${b.id}/`)];
  const urls = paths.map((path) => `<url><loc>${new URL(import.meta.env.BASE_URL + path, site)}</loc></url>`);
  return new Response(
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`,
    { headers: { 'Content-Type': 'application/xml' } },
  );
};
