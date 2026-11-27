// Number formatting, French (Québec) conventions: comma decimal, non-breaking space between thousands and before
// %, $ and unit letters ("4 597 837", "8,4 %", "310 G$", "73,9 k").
const NBSP = "\u00a0";

/** n with d decimals and a decimal comma. */
export const fixed = (n, d = 1) => Number(n).toFixed(d).replace(".", ",");

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e12) return fixed(n / 1e12, a >= 1e13 ? 1 : 2) + NBSP + "T";
  if (a >= 1e9) return fixed(n / 1e9, a >= 1e11 ? 0 : 1) + NBSP + "G";
  if (a >= 1e6) return fixed(n / 1e6, a >= 1e8 ? 0 : 1) + NBSP + "M";
  if (a >= 1e3) return fixed(n / 1e3, a >= 1e5 ? 0 : 1).replace(/,0$/, "") + NBSP + "k";
  return String(Math.round(n));
}

// Canadian dollars: "310 G$", "73,9 k$", "850 $".
export const money = (n) => {
  if (n == null) return "–";
  const c = compact(n);
  return /\d$/.test(c) ? c + NBSP + "$" : c + "$";
};
export const dollars = (n) => (n == null ? "–" : Math.round(n).toLocaleString("fr-CA") + NBSP + "$");
export const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("fr-CA"));
export const pct = (x, d = 1) => (x == null ? "–" : fixed(x * 100, d) + NBSP + "%");

export function yieldValue(y, v) {
  return y.unit === "usd" ? money(v) : compact(v);
}

export function popShort(n) {
  if (n >= 1e7) return Math.round(n / 1e6) + NBSP + "M";
  if (n >= 1e6) return fixed(n / 1e6, 1) + NBSP + "M";
  return Math.round(n / 1e3) + NBSP + "k";
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
