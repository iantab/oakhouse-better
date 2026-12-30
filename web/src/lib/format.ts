// Small text helpers shared by the pages and the browser scripts.

/** Escape text for an HTML string built in a script. */
export const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

/** 12,345 */
export const num = (n: number) => n.toLocaleString('en-US');

/** ¥12,345, or an em dash when there's no price. */
export const yen = (n: number | null | undefined) => (n == null ? '—' : `¥${num(n)}`);

/** "1 room", "1,204 rooms", "2 properties" (pass the plural when it isn't just +s). */
export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`;

/** A room's number; houses let as a whole are listed with just a dash. */
export const roomName = (number: string) => (number === '-' ? 'Whole house' : number);

/** Shown under a price that dropped recently. */
export const dropLabel = (before: number) => `↓ was ${yen(before)}`;

/** "3F", "B1F" for a basement, or an em dash when the floor isn't known. */
export const floorLabel = (floor: number | null | undefined) => (floor ? (floor < 0 ? `B${-floor}F` : `${floor}F`) : '—');

/** "29 Dec" in Japan, for a full time stamp. */
export const showDate = (time: string) => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'Asia/Tokyo' });
