// The site in English and Japanese. Every page is built twice, at / and at /ja/, from the same file in
// pages/[...lang]/. The texts are in i18n/en.json and i18n/ja.json, under the same keys.
import en from '../i18n/en.json';
import ja from '../i18n/ja.json';
import { num } from './format';
import { listingText } from './listing-texts';

export type Lang = 'en' | 'ja';
type Key = keyof typeof en;
/** The key of a text, e.g. "home.title". */
export type Text = Exclude<Key, `count.${string}`>;
/** What can be counted ("count.room.one": "{n} room"). */
export type Noun = Key extends infer K ? (K extends `count.${infer N}.other` ? N : never) : never;

/** Languages without a separate singular leave out the ".one" texts. */
const TEXTS: Record<Lang, Record<Text | `count.${Noun}.other`, string> & Partial<Record<Key, string>>> = { en, ja };

export interface Translator {
  /** The text in this language, with each {name} filled in. */
  (text: Text, values?: Record<string, string | number>): string;
  lang: Lang;
  /** Where this language's pages start, e.g. "/oakhouse-better/ja/". */
  home: string;
  /** "1 room", "1,204 rooms". */
  count(n: number, noun: Noun): string;
  /** A text from the listings (an amenity, a fee), which stays in English when we have no Japanese for it. */
  data(text: string): string;
}

const base = import.meta.env.BASE_URL;

const fill = (text: string, values: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (hole, name) => String(values[name] ?? hole));

export function translator(language?: string): Translator {
  const lang: Lang = language === 'ja' ? 'ja' : 'en';
  const texts = TEXTS[lang];
  const t = (text: Text, values: Record<string, string | number> = {}) => fill(texts[text], values);
  const count = (n: number, noun: Noun) =>
    fill((n === 1 && texts[`count.${noun}.one`]) || texts[`count.${noun}.other`], { n: num(n) });
  const data = lang === 'ja' ? listingText : (text: string) => text;
  return Object.assign(t, { lang, home: lang === 'ja' ? `${base}ja/` : base, count, data });
}

/** getStaticPaths for a page that exists in both languages. */
export const bothLanguages = () => [{ params: { lang: undefined } }, { params: { lang: 'ja' } }];

/** The operators have the same pages in Japanese, at the same address without the language. */
export const operatorUrl = (url: string, lang: Lang) =>
  lang === 'ja' ? url.replace('oakhouse.jp/eng/', 'oakhouse.jp/').replace('x-house.co.jp/en/', 'x-house.co.jp/') : url;
