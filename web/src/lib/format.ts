// Small text helpers shared by the pages and the browser scripts.
import type { Translator } from './i18n';

/** Escape text for an HTML string built in a script. */
export const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

/** 12,345 */
export const num = (n: number) => n.toLocaleString('en-US');

/** ¥12,345, or an em dash when there's no price. */
export const yen = (n: number | null | undefined) => (n == null ? '—' : `¥${num(n)}`);

/** A room's number; houses let as a whole are listed with just a dash. */
export const roomName = (number: string, t: Translator) => (number === '-' ? t('room.wholeHouse') : number);

/** Shown under a price that dropped recently. */
export const dropLabel = (before: number, t: Translator) => t('room.was', { price: yen(before) });

/** "3F", "B1F" for a basement, or an em dash when the floor isn't known. */
export const floorLabel = (floor: number | null | undefined) => (floor ? (floor < 0 ? `B${-floor}F` : `${floor}F`) : '—');

/** "29 Dec" in Japan, for a full time stamp. */
export const showDate = (time: string, t: Translator) =>
  new Date(time).toLocaleDateString(t.lang === 'ja' ? 'ja-JP' : 'en-GB', { day: 'numeric', month: 'short', timeZone: 'Asia/Tokyo' });
