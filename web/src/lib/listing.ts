// HTML for a building or room from the search index, shared by the scripts of the results and shortlist pages.
import { price } from './filter';
import { dropLabel, esc, yen } from './format';
import type { Text, Translator } from './i18n';
import { icon } from './icons';
import type { IndexProperty, IndexUnit, SearchIndex } from './types';

const EXT_ICON = icon('ext', 12, 'ext-icon');
const STATUS = { a: ['available', 'status.available'], s: ['soon', 'status.soon'], f: ['full', 'status.full'] } as const satisfies Record<string, [cls: string, label: Text]>;

/** Our page for a building; `stay` (months) opens it with that stay's total cost. */
export const buildingUrl = (home: string, p: IndexProperty, stay: number | null = null) =>
  `${home}${p.k === 'h' ? 'house' : 'apartment'}/${p.id}/${stay ? `?stay=${stay}` : ''}`;

/** Rooms open on the operator's own site (we only show facts, never their photos or text). */
export const extLink = (href: string, html: string, cls = '') =>
  `<a ${cls ? `class="${cls}" ` : ''}href="${esc(href)}" target="_blank" rel="noopener">${html}${EXT_ICON}</a>`;

export function statusHtml(u: IndexUnit, fresh: boolean, t: Translator) {
  const [cls, label] = STATUS[u.s];
  const when = u.s === 's' && u.d ? `<div class="text-xs whitespace-nowrap text-muted-foreground">${t('room.fromDate', { date: esc(u.d) })}</div>` : '';
  return `<span class="badge status-${cls}">${t(label)}</span>${fresh ? ` <span class="badge is-new">${t('room.new')}</span>` : ''}${when}`;
}

export function genderHtml(u: IndexUnit, index: SearchIndex, t: Translator) {
  const has = (key: string) => u.am.includes(index.amenities.indexOf(key));
  const gender = has('women_only') ? ['women', t('room.womenOnly')] : has('men_only') ? ['men', t('room.menOnly')] : null;
  return gender ? `<div class="mt-1"><span class="badge gender-${gender[0]}">${gender[1]}</span></div>` : '';
}

export const monthlyHtml = (u: IndexUnit, t: Translator) =>
  `<strong>${yen(price(u))}</strong>${u.pd ? `<div class="price-drop">${dropLabel(u.pd, t)}</div>` : ''}${u.t != null && u.r != null && u.t !== u.r ? `<div class="text-xs text-muted-foreground">${t('room.rent', { price: yen(u.r) })}</div>` : ''}`;
