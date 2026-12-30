// Rooms the visitor has saved, kept in their own browser (localStorage). Base.astro wires up the save buttons and
// the count in the header; /shortlist/ compares the rooms.
import { esc, roomName } from './format';
import { translator, type Translator } from './i18n';
import { icon } from './icons';
import { storedList } from './stored';
import type { Operator } from './types';

export const SAVED_CHANGED = 'savedrooms';

/** A room's key, the same as in scraper/history.py. Xross room ids are unique on their own, and an apartment
 *  building's id changes when its first unit is delisted; Oakhouse room ids are only unique within a building. */
export const roomKey = (operator: Operator, building: number, room: string) => (operator === 'x' ? `x/${room}` : `${building}/${room}`);

const store = storedList('shortlist', (k): k is string => typeof k === 'string');

/** Keys of the saved rooms, in the order they were saved. */
export const savedRooms = store.get;

export function setSavedRooms(keys: string[]) {
  store.set([...new Set(keys)]);
  syncSaved();
}

function toggleRoom(key: string) {
  const saved = savedRooms();
  setSavedRooms(saved.includes(key) ? saved.filter((k) => k !== key) : [...saved, key]);
}

/** The heart button that saves a room or takes it off the list. syncSaved() fills in whether it's saved. */
export const saveButton = (key: string, number: string, t: Translator) =>
  `<button class="btn save-room" data-variant="ghost" data-size="icon-sm" type="button" data-save="${esc(key)}" aria-pressed="false" aria-label="${t('shortlist.saveRoom', { number: esc(roomName(number, t)) })}" title="${t('shortlist.save')}">${icon('heart', 16)}</button>`;

/** Show the current shortlist in the page: the header's count and every save button. Call it after adding buttons.
 *  Fires SAVED_CHANGED on the document, for pages that show more than that. */
export function syncSaved() {
  const t = translator(document.documentElement.lang);
  const saved = new Set(savedRooms());
  for (const el of document.querySelectorAll<HTMLElement>('[data-saved-count]')) {
    el.textContent = String(saved.size);
    el.hidden = !saved.size;
  }
  for (const button of document.querySelectorAll<HTMLElement>('[data-save]')) {
    const on = saved.has(button.dataset.save!);
    button.setAttribute('aria-pressed', String(on));
    button.title = t(on ? 'shortlist.unsave' : 'shortlist.save');
  }
  document.dispatchEvent(new Event(SAVED_CHANGED));
}

/** Once per page: make save buttons work, and follow changes made in other tabs. */
export function setupShortlist() {
  document.addEventListener('click', (e) => {
    const button = (e.target as Element).closest<HTMLElement>('[data-save]');
    if (button) toggleRoom(button.dataset.save!);
  });
  window.addEventListener('storage', (e) => {
    if (e.key === store.key || e.key === null) syncSaved();
  });
  // Coming back with the Back button can restore the page as it was before other pages changed the list
  window.addEventListener('pageshow', syncSaved);
  syncSaved();
}
