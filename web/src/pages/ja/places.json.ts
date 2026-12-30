// ja/places.json: Japanese names for the places in search-index.json (lib/places.ts), for the Japanese pages' scripts.
import { getData } from '../../lib/data';
import { placeNames } from '../../lib/places';

export const GET = () => {
  const { index, areas, stations } = getData();
  return Response.json(placeNames(index, areas, stations));
};
