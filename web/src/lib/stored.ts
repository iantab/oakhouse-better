// Lists kept in the visitor's own browser (localStorage): the shortlist and the saved searches.

/** A list under one localStorage key. When the browser blocks storage it still works until the page is left. */
export function storedList<T>(key: string, valid: (item: unknown) => item is T) {
  let memory: T[] = [];
  return {
    key,
    get(): T[] {
      try {
        const list: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
        return Array.isArray(list) ? list.filter(valid) : [];
      } catch {
        return memory;
      }
    },
    set(list: T[]) {
      memory = list;
      try {
        localStorage.setItem(key, JSON.stringify(list));
      } catch {}
    },
  };
}
