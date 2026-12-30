// What a stay costs in all: monthly cost plus the one-time fees the listing states. Used by the results, map and
// building pages.
import { yen } from './format';
import type { IndexProperty, IndexUnit } from './types';

/** Lengths of stay to choose from, in months. */
export const STAYS = [1, 2, 3, 4, 5, 6, 9, 12, 18, 24];

export interface RoomCost {
  /** Rent + maintenance. */
  monthly: number | null | undefined;
  /** Contract / registration fee (flexible leases). */
  fee?: number | null;
  /** The operator's own estimate of what is paid up front, first month included (standard leases). */
  initial?: number | null;
  /** Fee for moving out. */
  moveOut?: number | null;
}

export interface StayCost {
  /** Paid at the start: the first month and the one-time fees. */
  upfront: number;
  /** Everything paid over the stay. */
  total: number;
  /** The listing doesn't state its one-time fees, so both are too low. */
  partial: boolean;
}

/** The cost of staying `months` months, or null when the listing has no price. */
export function stayCost({ monthly, fee, initial, moveOut }: RoomCost, months: number): StayCost | null {
  if (monthly == null) return null;
  const upfront = initial ?? monthly + (fee ?? 0);
  return { upfront, total: upfront + monthly * (months - 1) + (moveOut ?? 0), partial: initial == null && fee == null };
}

/** The same for a room in the search index. */
export const unitCost = (p: IndexProperty, u: IndexUnit, months: number) =>
  stayCost({ monthly: u.t ?? u.r, fee: u.fe, initial: u.ic, moveOut: p.mo }, months);

/** What the totals leave out; shown wherever they are. */
export const COST_NOTE =
  'Totals are estimates: the monthly cost plus the one-time fees each listing states. They include any refundable ' +
  'deposit and leave out free-rent offers. Guarantor, renewal and utility costs can come on top, and standard leases ' +
  'can charge for leaving early. A + means the listing states no one-time fees.';

/** A cost cell's content: "¥830,000" over "¥180,000 upfront", with a + when the fees aren't known. */
export function costHtml(cost: StayCost | null) {
  if (!cost) return yen(null);
  const plus = cost.partial ? '+' : '';
  return `<strong>${yen(cost.total)}${plus}</strong><div class="text-xs text-muted-foreground">${yen(cost.upfront)}${plus} upfront</div>`;
}
