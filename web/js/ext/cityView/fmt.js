// Number formatting for the City View: format.js's compact helpers with a roll-over fix, so a value that rounds up
// to the next unit reads "1,0 M" rather than "1000 k" (e.g. a metro of 999 600 people). format.js is shared
// with the rest of the app; this wrapper keeps the same output for every other value.
import { compact as baseCompact, popShort as basePopShort, money as baseMoney } from "../../format.js";

const UNITS = [[1e12, "T"], [1e9, "G"], [1e6, "M"], [1e3, "k"]];

/** The value to format instead of n when fmt(n) would print 1000 of a unit (the next unit's size), else n. */
function rolled(n, fmt) {
  if (n == null || Number.isNaN(n)) return n;
  const m = /^-?1000(?:,0+)?\u00a0([kMGT])$/.exec(fmt(n));
  if (!m) return n;
  const i = UNITS.findIndex(([, u]) => u === m[1]);
  return i < 1 ? n : Math.sign(n) * UNITS[i - 1][0];
}

export const compact = (n) => baseCompact(rolled(n, baseCompact));
export const money = (n) => baseMoney(rolled(n, baseCompact));
export const yieldValue = (y, v) => (y.unit === "usd" ? money(v) : compact(v));
export const popShort = (n) => basePopShort(rolled(n, basePopShort));
