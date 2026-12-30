// Japanese for texts from the listings and the station data, which only come in English. The operators' wordings are
// in i18n/listings.ja.json, exactly as they appear there; the ones with a number in them are here.
import groups from '../i18n/listings.ja.json';

const texts = new Map<string, string>(Object.values(groups).flatMap((group) => Object.entries(group)));

const patterns: [RegExp, string | ((...parts: string[]) => string)][] = [
  [
    /^(.*?) ?(\d+)-story building(?: Year Built:(\d+)\/0?(\d+))?$/,
    (_, structure, floors, year, month) => `${texts.get(structure) ?? structure} ${floors}階建て${year ? `（${year}年${month}月築）` : ''}`.trim(),
  ],
  [/^(\d+) times a Week$/, '週$1回'],
  [/^Monthly (\d+) times$/, '月$1回'],
  [/^(\d+) times a Week Monthly (\d+) times$/, '週$1回・月$2回'],
  [/^(\d+) people$/, '$1名'],
  [/^(\d+) to (\d+) years old$/, '$1歳～$2歳'],
  [/^([\d,]+) ?yen$/, '$1円'],
  [/^([\d,]+) yen → ([\d,]+) yen$/, '$1円 → $2円'],
  [/^([\d,]+) yen\(Excluding tax\)$/, '$1円（税別）'],
  [/^¥([\d,]+) \(tax incl\.\)$/, '$1円（税込）'],
  [/^([\d.]+)month$/, '$1か月'],
  [/^([\d.]+)month \((?:Rent Only|Rent-free period \(rent only\))\)$/, '$1か月（賃料のみ）'],
  // The rest of these is cut off in the listing
  [/^([\d.]+)month \((?:\*If you terminate|\*Short-term|Less than 1 year cancellation).*$/, '$1か月（短期解約の場合は違約金あり）'],
  [/^([\d.]+) months of rent\.$/, '賃料の$1か月分'],
  [/^(\d+) year and 0 month$/, '$1年'],
  [/^(\d+) year and (\d+) month$/, '$1年$2か月'],
  [/^(¥[\d,]+) ※）Estimate based on a contract date of the first day of the month\.$/, '$1（契約日が月初1日の場合の概算）'],
  [/^Initial cost ([\d,]+) yen(?: off)? campaign$/, (text, amount) => `初期費用${amount}円${text.includes(' off ') ? 'オフ' : ''}キャンペーン`],
  [/^¥([\d,]+) off initial fee$/, '初期費用$1円オフ'],
  [/^¥([\d,]+) Off (?:Initial )?Contract Fee(?: Campaign)?$/i, '契約料$1円オフ'],
  [
    /^Monthly Rent ¥([\d,]+) Off Until the End of (\w+)$/i,
    (text, amount, name) => {
      const month = new Date(`${name} 1, 2000`).getMonth() + 1; // NaN when it isn't a month
      return month ? `${month}月末まで月額賃料${amount}円オフ` : text;
    },
  ],
  [/^Subscription required Initial Security Deposit: (\d+)% of the total rent; Upon re…$/, '加入要（初回保証料：月額賃料等の$1%。更新時にも費用がかかります）'],
  [/^Subscription required (.+)$/, '加入要 $1'],
  [/^Available ([A-Z].+)$/, '利用可 $1'],
  [/^(?:Room )?Cleaning Fees? at the Time of (?:Contra|Signin|Contract).*$/i, 'ルームクリーニング費用（契約時）'],
  [/^Move-Out Cleaning Fee .*$/, '退去時クリーニング費用'],
  [/^Premi(?:um|er) Desk\b.*$/, 'プレミアムデスク（2年・税込）'],
];

/** The Japanese of a listing text, or the text itself when we don't have any. */
export function listingText(text: string): string {
  const exact = texts.get(text);
  if (exact != null) return exact;
  const found = patterns.find(([pattern]) => pattern.test(text));
  if (!found) return text;
  const [pattern, to] = found;
  return typeof to === 'string' ? text.replace(pattern, to) : text.replace(pattern, to);
}
