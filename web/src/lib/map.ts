// The /map/ page's MapLibre map: one clustered point per building that matches the filters.
// Tiles are OpenFreeMap's (no API key); MapLibre is only loaded by the map page.
import { GeolocateControl, LngLatBounds, Map as MapLibre, NavigationControl, Popup, setWorkerUrl, type ExpressionSpecification, type GeoJSONSource, type MapGeoJSONFeature } from 'maplibre-gl';
import type { Feature, FeatureCollection, Point } from 'geojson';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre 6 can't find its worker inside a bundle; Vite emits it as a file and gives us the URL
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import { unitCost } from './cost';
import { categoryLabel, hasLocation, OPERATORS, price, type Group } from './filter';
import { esc, yen } from './format';
import type { Lang, Translator } from './i18n';
import { icon } from './icons';
import { buildingUrl } from './listing';

setWorkerUrl(workerUrl);

const STYLES = { light: 'https://tiles.openfreemap.org/styles/liberty', dark: 'https://tiles.openfreemap.org/styles/dark' };
const SOURCE = 'buildings';
// Point colours per operator, matching the site's brand green for Oakhouse; `both` is for clusters that mix them.
// The legend's dots (.dot-* in global.css) use the same ones.
const OP_COLOURS = {
  light: { o: '#1f7a5c', x: '#c2410c', both: '#475569' },
  dark: { o: '#5fd4a6', x: '#fb923c', both: '#cbd5e1' },
};
const FONT = ['Noto Sans Regular'];
// Place names: wards/cities in indigo (distinct from the green/orange building dots), neighbourhoods in slate
const LABEL_COLOURS = {
  light: { ward: '#4338ca', area: '#334155', halo: '#ffffff' },
  dark: { ward: '#a5b4fc', area: '#cbd5e1', halo: 'rgba(0,0,0,0.85)' },
};
const WARD_CLASSES = ['city', 'town', 'village'];

type Theme = 'light' | 'dark';
const theme = (): Theme => (document.documentElement.classList.contains('dark') ? 'dark' : 'light');

export function toGeoJSON(groups: Group[], t: Translator, stay: number | null = null): FeatureCollection<Point> {
  const features: Feature<Point>[] = [];
  for (const g of groups) {
    const p = g.prop;
    if (!hasLocation(p)) continue;
    const prices = g.units.map(price).filter((n): n is number => n != null);
    const totals = stay ? g.units.map((u) => unitCost(p, u, stay)).filter((c) => c != null) : [];
    const cheapest = totals.length ? totals.reduce((a, b) => (b.total < a.total ? b : a)) : null;
    features.push({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [p.lng, p.lat] },
      properties: {
        id: p.id,
        op: p.o,
        name: p.n,
        kind: `${categoryLabel(p.c, t)} · ${t(OPERATORS[p.o].name)}`,
        rooms: g.units.length,
        from: prices.length ? Math.min(...prices) : null,
        total: cheapest && stay ? t('room.fromPriceFor', { price: `<strong>${yen(cheapest.total)}${cheapest.partial ? '+' : ''}</strong>`, months: t.count(stay, 'month') }) : '',
        station: p.st[0] ? `${p.st[0][0]}${p.st[0][1] != null ? ` · ${t('station.walk', { n: p.st[0][1] })}` : ''}` : '',
        href: buildingUrl(t.home, p, stay),
        maps: `https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lng}`,
      },
    });
  }
  return { type: 'FeatureCollection', features };
}

function popupHtml(f: MapGeoJSONFeature, t: Translator) {
  const p = f.properties as Record<string, string | number | null>;
  const rooms = Number(p.rooms);
  return `<div class="map-popup">
    <div class="body">
      <p class="text-xs text-muted-foreground">${esc(p.kind)}</p>
      <h3 class="font-semibold leading-snug">${esc(p.name)}</h3>
      <p class="text-sm">${t.count(rooms, 'matchingRoom')}${p.from != null && p.from !== '' ? ` · ${t('room.fromPrice', { price: `<strong>${yen(Number(p.from))}</strong>` })}` : ''}</p>
      ${p.total ? `<p class="text-sm">${p.total}</p>` : ''}
      ${p.station ? `<p class="text-xs text-muted-foreground">${esc(p.station)}</p>` : ''}
      <a class="btn w-full" data-size="sm" href="${esc(p.href)}">${t('map.viewBuilding')} →</a>
      <a class="btn w-full" data-size="sm" data-variant="outline" href="${esc(p.maps)}" target="_blank" rel="noopener">${t('listings.googleMaps')}${icon('ext', 12, 'ext-icon')}</a>
    </div>
  </div>`;
}

/** Labels in the page's language where OSM has the name in it. */
function placeNameLanguage(map: MapLibre, lang: Lang) {
  for (const layer of map.getStyle().layers ?? []) {
    if (layer.type !== 'symbol' || layer.id.startsWith('cluster')) continue;
    // Only names: road signs show the road's number (`ref`)
    if (!JSON.stringify(map.getLayoutProperty(layer.id, 'text-field') ?? '').includes('name')) continue;
    map.setLayoutProperty(layer.id, 'text-field', ['coalesce', ['get', `name:${lang}`], ['get', `name_${lang}`], ['get', 'name']]);
  }
}

/** Coloured, haloed place names so wards stand out (the stock styles use thin black / dim grey). */
function placeLabelStyle(map: MapLibre) {
  const c = LABEL_COLOURS[theme()];
  const isWard: ExpressionSpecification = ['match', ['get', 'class'], WARD_CLASSES, true, false];
  for (const layer of map.getStyle().layers ?? []) {
    if (layer.type !== 'symbol' || layer['source-layer'] !== 'place') continue;
    map.setPaintProperty(layer.id, 'text-color', ['case', isWard, c.ward, c.area]);
    map.setPaintProperty(layer.id, 'text-halo-color', c.halo);
    map.setPaintProperty(layer.id, 'text-halo-width', ['case', isWard, 2, 1.5]);
    map.setPaintProperty(layer.id, 'text-halo-blur', 0);
    map.setLayoutProperty(layer.id, 'text-font', ['case', isWard, ['literal', ['Noto Sans Bold']], ['literal', FONT]]);
    // Prefecture/country labels keep the style's own sizing; wards and neighbourhoods get a readable size
    if (/country|state/.test(layer.id)) continue;
    map.setLayoutProperty(layer.id, 'text-transform', 'none');
    map.setLayoutProperty(layer.id, 'text-size', [
      'interpolate', ['linear'], ['zoom'],
      8, ['case', isWard, 12, 10],
      12, ['case', isWard, 15, 12],
      15, ['case', isWard, 17, 13],
    ]);
  }
}

function addLayers(map: MapLibre, data: FeatureCollection) {
  const t = theme();
  const colours = OP_COLOURS[t];
  map.addSource(SOURCE, {
    type: 'geojson',
    data,
    cluster: true,
    clusterMaxZoom: 13,
    clusterRadius: 45,
    // How many of a cluster's buildings are Xross House's
    clusterProperties: { xross: ['+', ['case', ['==', ['get', 'op'], 'x'], 1, 0]] },
  });
  map.addLayer({
    id: 'clusters',
    type: 'circle',
    source: SOURCE,
    filter: ['has', 'point_count'],
    paint: {
      'circle-color': ['case', ['==', ['get', 'xross'], 0], colours.o, ['==', ['get', 'xross'], ['get', 'point_count']], colours.x, colours.both],
      'circle-opacity': 0.85,
      'circle-radius': ['step', ['get', 'point_count'], 15, 10, 19, 50, 24, 200, 30],
      'circle-stroke-width': 2,
      'circle-stroke-color': t === 'dark' ? '#0a0a0a' : '#ffffff',
    },
  });
  map.addLayer({
    id: 'cluster-count',
    type: 'symbol',
    source: SOURCE,
    filter: ['has', 'point_count'],
    layout: { 'text-field': '{point_count_abbreviated}', 'text-font': FONT, 'text-size': 12, 'text-allow-overlap': true },
    paint: { 'text-color': t === 'dark' ? '#0a0a0a' : '#ffffff' },
  });
  map.addLayer({
    id: 'buildings',
    type: 'circle',
    source: SOURCE,
    filter: ['!', ['has', 'point_count']],
    paint: {
      'circle-color': ['match', ['get', 'op'], 'x', colours.x, colours.o],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 5, 16, 9],
      'circle-stroke-width': 2,
      'circle-stroke-color': t === 'dark' ? '#0a0a0a' : '#ffffff',
    },
  });
}

export interface BuildingMap {
  /** Show these buildings; `stay` (months) adds what that long costs to the popups. */
  setGroups(groups: Group[], stay?: number | null): void;
}

/** Create the map in `container`; the first setGroups() call also fits the view to the points. */
/** Whether the visitor was just here: Back, reloading, or the other language. A link to the map starts afresh. */
function isReturn() {
  const [visit] = performance.getEntriesByType('navigation') as PerformanceNavigationTiming[];
  if (visit?.type === 'reload' || visit?.type === 'back_forward') return true;
  const from = document.referrer ? new URL(document.referrer).pathname : '';
  return from.endsWith('/map/') && from !== location.pathname;
}

/** Where the visitor left the map of this search, kept in this browser tab for when they return. Not in the address:
 *  after "find my location", a copied link would give away where they are. */
const lastView = {
  get(): { center: [number, number]; zoom: number } | null {
    if (!isReturn()) return null;
    try {
      const { search, center, zoom } = JSON.parse(sessionStorage.getItem('map') ?? '{}');
      return search === location.search ? { center, zoom } : null;
    } catch {
      return null; // storage is blocked
    }
  },
  set(map: MapLibre) {
    try {
      sessionStorage.setItem('map', JSON.stringify({ search: location.search, center: map.getCenter().toArray(), zoom: map.getZoom() }));
    } catch {}
  },
};

export function createMap(container: HTMLElement, t: Translator): BuildingMap {
  let data: FeatureCollection<Point> = { type: 'FeatureCollection', features: [] };
  const last = lastView.get();
  let fitted = false;
  let ready = false;
  let popup: Popup | null = null;
  const map = new MapLibre({
    container,
    style: STYLES[theme()],
    ...(last ?? { center: [137.5, 36.2], zoom: 4.3 }), // all of Japan until the data arrives
    attributionControl: { compact: true },
    fadeDuration: 0,
    locale: {
      'NavigationControl.ZoomIn': t('map.zoomIn'),
      'NavigationControl.ZoomOut': t('map.zoomOut'),
      'GeolocateControl.FindMyLocation': t('map.locate'),
      'GeolocateControl.LocationNotAvailable': t('map.noLocation'),
      'AttributionControl.ToggleAttribution': t('map.credits'),
      'Popup.Close': t('map.close'),
      'Map.Title': t('nav.map'),
    },
  });
  map.addControl(new NavigationControl({ showCompass: false }), 'top-right');
  map.addControl(new GeolocateControl({}), 'top-right');

  const fit = () => {
    if (fitted || !ready || !data.features.length) return;
    fitted = true;
    const places = data.features.map((f) => f.geometry.coordinates as [number, number]);
    if (last && places.some((place) => map.getBounds().contains(place))) return;
    const b = new LngLatBounds();
    for (const place of places) b.extend(place);
    map.fitBounds(b, { padding: 40, maxZoom: 14, duration: 0 });
  };

  window.addEventListener('pagehide', () => {
    if (fitted) lastView.set(map);
  });

  // Re-adds our source/layers after a style change (theme toggle) as well as on first load
  map.on('style.load', () => {
    placeNameLanguage(map, t.lang);
    placeLabelStyle(map);
    addLayers(map, data);
    ready = true;
    fit();
  });

  map.on('click', 'clusters', async (e) => {
    const f = e.features?.[0];
    if (!f) return;
    const zoom = await map.getSource<GeoJSONSource>(SOURCE)!.getClusterExpansionZoom(f.properties.cluster_id);
    map.easeTo({ center: (f.geometry as Point).coordinates as [number, number], zoom });
  });
  map.on('click', 'buildings', (e) => {
    const f = e.features?.[0];
    if (!f) return;
    popup?.remove();
    popup = new Popup({ maxWidth: '260px', offset: 10, className: 'heya-popup' })
      .setLngLat((f.geometry as Point).coordinates as [number, number])
      .setHTML(popupHtml(f, t))
      .addTo(map);
  });
  for (const layer of ['clusters', 'buildings']) {
    map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'));
    map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''));
  }

  // Follow the site's light/dark toggle (Base.astro flips html.dark)
  let current = theme();
  new MutationObserver(() => {
    if (theme() === current) return;
    current = theme();
    ready = false;
    map.setStyle(STYLES[current]);
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });

  return {
    setGroups(groups, stay) {
      popup?.remove(); // its building may no longer match
      data = toGeoJSON(groups, t, stay);
      if (ready) map.getSource<GeoJSONSource>(SOURCE)?.setData(data);
      fit();
    },
  };
}
