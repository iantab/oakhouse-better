// Small text helpers shared by the pages and the browser scripts.
import type { Translator } from './i18n';

/** Escape text for an HTML string built in a script. */
export const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

/** 12,345 */
export const num = (n: number) => n.toLocaleString('en-US');

/** ¥12,345, or an em dash when there's no price. */
export const yen = (n: number | null | undefined) => (n == null ? '—' : `¥${num(n)}`);

// Hotels name their rooms instead of numbering them, in Japanese on the operators' English pages too
const ROOM_WORDS: [RegExp, string][] = [
  [/（/g, ' ('], [/）/g, ')'], [/(\d+)号室/g, '$1'], [/管理人室/g, "manager's room"],
  [/サイド\s*バイ\s*サイド/g, 'side by side '], [/ワン\s*オブ\s*ア\s*カインド/g, 'one of a kind '],
  [/(\d+)ベッドルーム/g, '$1-bedroom '], [/ファミリールーム/g, 'family room '],
  [/エグゼクティブ/g, 'executive '], [/デラックス/g, 'deluxe '], [/プレミア/g, 'premier '], [/スタジオ/g, 'studio '],
  [/ダブル/g, 'double '], [/ツイン/g, 'twin '], [/キッチンあり/g, 'with kitchen'], [/キッチンなし/g, 'no kitchen'],
];

/** "デラックスツイン（キッチンなし）" → "Deluxe twin (no kitchen)"; unchanged when it has a word that isn't known. */
function englishRoomName(name: string) {
  if (!/[\u3040-\u30ff\u4e00-\u9fff]/.test(name)) return name;
  const english = ROOM_WORDS.reduce((text, [pattern, to]) => text.replace(pattern, to), name);
  if (/[\u3040-\u30ff\u4e00-\u9fff]/.test(english)) return name;
  const tidy = english.replace(/\s+/g, ' ').replace(/ \)/g, ')').trim();
  return tidy[0].toUpperCase() + tidy.slice(1);
}

/** A room's number or name; houses let as a whole are listed with just a dash. */
export const roomName = (number: string, t: Translator) =>
  number === '-' ? t('room.wholeHouse') : t.lang === 'ja' ? number : englishRoomName(number);

/** Shown under a price that dropped recently. */
export const dropLabel = (before: number, t: Translator) => t('room.was', { price: yen(before) });

/** "3F", "B1F" for a basement, or an em dash when the floor isn't known. */
export const floorLabel = (floor: number | null | undefined) => (floor ? (floor < 0 ? `B${-floor}F` : `${floor}F`) : '—');

/** "29 Dec" in Japan, for a full time stamp. */
export const showDate = (time: string, t: Translator) =>
  new Date(time).toLocaleDateString(t.lang === 'ja' ? 'ja-JP' : 'en-GB', { day: 'numeric', month: 'short', timeZone: 'Asia/Tokyo' });
