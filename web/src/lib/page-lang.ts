// The language of the page a browser script runs in.
import { translator } from './i18n';

export const t = translator(document.documentElement.lang);
