// Number formatting for the advisor kit, built on web/js/format.js.
// Formats follow lenses.json / counties.json: int | usd | pct (0..1 fraction) | float | minutes | years | km2 | text,
// plus a few of our own: money (compact $), signed (signed %), lq (×1,23), mw, count, ratio (×4,2).
// User-visible numbers follow French (Québec) conventions: decimal comma, no-break space before units, % and $.
import { compact, dollars, fixed, int, money, pct } from "../../../format.js";

const NB = "\u00a0";
import { fin } from "./util.js";

export { compact, dollars, int, money, pct };

export const signedPct = (g, d = 1) => (fin(g) ? `${g >= 0 ? "+" : "−"}${fixed(Math.abs(g * 100), d)}${NB}%` : "–");

// Counts to three significant figures (1.12M vs 1.11M rather than 1.1M twice).
export function count3(n) {
  if (!fin(n)) return "–";
  const a = Math.abs(n);
  const sig = (d, unit) => fixed(n / d, a / d >= 100 ? 0 : a / d >= 10 ? 1 : 2) + NB + unit;
  if (a >= 1e12) return sig(1e12, "T");
  if (a >= 1e9) return sig(1e9, "G");
  if (a >= 1e6) return sig(1e6, "M");
  if (a >= 1e4) return sig(1e3, "k");
  return int(n);
}

export const mw = (v) => (fin(v) ? (Math.abs(v) >= 10000 ? `${fixed(v / 1000, v >= 1e5 ? 0 : 1)}${NB}GW` : `${int(v)}${NB}MW`) : "–");

/** Full-ish text for a value in a given format (tables, tooltips). */
export function fmtValue(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  switch (format) {
    case "int": case "count": return Math.abs(v) >= 1e6 ? count3(v) : int(v);
    case "usd": return Math.abs(v) >= 1e6 ? money(v) : dollars(v);
    case "money": return money(v);
    case "pct": return pct(v);
    case "signed": return signedPct(v);
    case "lq": return `×${fixed(v, 2)}`;
    case "ratio": return `×${fixed(v, 1)}`;
    case "minutes": return `${fixed(v, 1)}${NB}min`;
    case "years": return `${fixed(v, 1)}${NB}ans`;
    case "km2": return `${int(v)}${NB}km²`;
    case "mw": return mw(v);
    case "float": return Math.abs(v) >= 100 ? int(v) : Math.abs(v) >= 10 ? fixed(v, 1) : fixed(v, 2);
    default:
      if (unit === "MW") return mw(v);
      return Math.abs(v) >= 1e4 ? count3(v) : Math.abs(v) >= 100 ? int(v) : fixed(v, 2);
  }
}

/** Compact text for a table cell, so numbers fit narrow columns: 121 k$, 9,4 M, +2,1 %, 12,3 %, 4 210 km². */
export function fmtCell(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  const a = Math.abs(v);
  switch (format) {
    case "int": case "count": return a >= 1e4 ? count3(v) : int(v);
    case "usd": return a >= 1e4 ? `${count3(v)}${NB}$` : dollars(v);
    case "money": return money(v);
    case "km2": return a >= 1e5 ? `${count3(v)}${NB}km²` : `${int(v)}${NB}km²`;
    case "float": return a >= 1e4 ? count3(v) : fmtValue(format, v, unit);
    default: return fmtValue(format, v, unit);
  }
}

/** Short text for axis ticks and chips. */
export function fmtShort(format, v) {
  if (!fin(v)) return "–";
  switch (format) {
    case "usd": case "money": return money(v);
    case "pct": return `${fixed(v * 100, Math.abs(v) < 0.1 && v !== 0 ? 1 : 0).replace(/,0$/, "")}${NB}%`;
    case "signed": return `${v > 0 ? "+" : v < 0 ? "−" : ""}${fixed(Math.abs(v * 100), 1).replace(/,0$/, "")}${NB}%`;
    case "lq": case "ratio": return `×${fixed(v, 1).replace(/,0$/, "")}`;
    case "mw": return mw(v);
    case "minutes": case "years": return String(+v.toFixed(0));
    default: return Math.abs(v) >= 1000 ? compact(v) : String(+v.toPrecision(3)).replace(".", ",");
  }
}

/** Parse "1,5 M", "250 k", "12 %", "80 k$", "-3 %" (also the old dot form "1.5M", "$80K") into a number in the field's units (pct → fraction). */
export function parseNum(text, format) {
  if (text == null) return null;
  let s = String(text).trim().replace(/[$\s\u00a0\u202f]/g, "").replace(/^−/, "-");
  // "1,234.5" (old form: commas are thousands) vs "1,5" (French: comma is the decimal mark)
  s = s.includes(".") ? s.replace(/,/g, "") : s.replace(",", ".");
  if (!s) return null;
  let isPct = false;
  if (s.endsWith("%")) { isPct = true; s = s.slice(0, -1); }
  const m = /^(-?\d*\.?\d+)([kmgbt]?)$/i.exec(s);
  if (!m) return null;
  let v = parseFloat(m[1]) * ({ "": 1, k: 1e3, m: 1e6, g: 1e9, b: 1e9, t: 1e12 })[m[2].toLowerCase()];
  if ((format === "pct" || format === "signed") && (isPct || Math.abs(v) > 1)) v /= 100;
  return v;
}
