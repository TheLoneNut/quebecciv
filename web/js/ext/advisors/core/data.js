// The advisors' data model: three "levels" (states = régions, metros = villes (RMR ou AR), counties = MRC) of rows with typed fields, plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (counties.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
import { fin, ratio } from "./util.js";
import { frameBox } from "./frame.js";
import { EARN_MIX } from "../../../earnings.js";

const COUNTY_LENS = {
  density: "density", income: "income", home_value: "home", lowincome: "lowincome", median_age: "age", immigrants: "immigrants",
  bachelors: "bachelors", cellular: "cellular", commute: "commute", homeownership: "homeownership", uninsured: "uninsured",
  forest: "forest", developed: "developed",
  // county lenses that have no Quebec data yet (faith, amenities, disasters, veterans), kept from the original design
  faith: "faith", faith_tradition: "faith_tradition", amenities: "amenities", disasters: "disasters", veterans_pct: "veterans",
};
// County measures we can roll up to states and metros as population-weighted means.
const ROLLUP = ["density", "lowincome", "median_age", "immigrants", "bachelors", "broadband", "commute", "homeownership", "uninsured", "faith", "amenities"];
// Rolled-up means that only approximate the area's true value (a median, a mean of rates or of an index).
const APPROX = new Set(["median_age", "commute", "faith", "amenities"]);
// County counts summed to states and metros, with their share recomputed from the implied denominators
// (count ÷ share = the county's base population), so the area's share is exact, not a mean of county shares.
const SUMS = [["veterans", "veterans_pct"], ["armed_forces", "armed_forces_pct"]];
const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
export const LAND_LABEL = {
  forest: "Forêt", crop: "Terres cultivées", pasture: "Pâturages et foin", grass: "Prairie", shrub: "Arbustes et landes", wetland: "Milieux humides", developed: "Zones bâties",
};
export const LAND_COLOR = {
  forest: "#3f7a3a", crop: "#d2c457", pasture: "#93b852", grass: "#b9b06a", shrub: "#c9a874", wetland: "#4f9a86", developed: "#9a8f9e",
};
export { LAND_KEYS };

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyOf[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  // cell → metro: footprints, smaller metros first so a bigger metro's majority wins; then every city's own cell.
  const cellMetro = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellMetro.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellMetro.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "Recensement de 2021";
  const countyVintage = counties?.vintage || "Recensement de 2021";

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "Économie", derived: !!o.derived });
  const econFields = (src) => [
    F("population", "Population", "int", { unit: "personnes", source: src, group: "Population", description: `Résidents (${vintage}).`, lens: "density" }),
    F("growth", "Croissance", "signed", { unit: "variation de la population", higher_is: "neutral", source: "statcan_population", group: "Population", description: `Variation de la population ${(nat.growth_years || []).join("–")} (estimations de population de Statistique Canada, mêmes limites les deux années).` }),
    F("gdp", "PIB", "money", { unit: "$ par année", source: "isq_gdp", description: `${nation.gdp_vintage || "Statistique Québec"} : PIB en dollars courants, compté là où le travail est effectué.` }),
    F("gdp_pc", "PIB par habitant", "usd", { unit: "$ par résident", higher_is: "good", source: "isq_gdp", description: "PIB ÷ résidents (année du PIB ÷ année de la population)." }),
    F("median_income", "Revenu", "usd", { unit: "revenu médian des ménages", higher_is: "good", source: src, group: "Prospérité", description: `Revenu total médian des ménages en 2020 (Recensement de 2021; la partie québécoise pour Ottawa–Gatineau, Campbellton et Hawkesbury).`, lens: "income" }),
    F("median_rent", "Loyer", "usd", { unit: "loyer brut médian / mois", source: src, group: "Prospérité", description: `Loyer brut médian par mois (${vintage}).` }),
    F("home_value", "Valeur des maisons", "usd", { unit: "évaluation moyenne d’une résidence", source: "mamh_profil_financier", group: "Prospérité", description: "Évaluation foncière moyenne uniformisée d’une résidence d’un logement, condominiums inclus (Profil financier des municipalités, MAMH, 2025). Une moyenne foncière en retard sur le marché, non une médiane. Pour une ville, la moyenne de ses MRC pondérée selon la population qu’elles ont dans la ville.", lens: "home" }),
    F("affordability", "Valeur ÷ revenu", "ratio", { unit: "années de revenu", higher_is: "bad", group: "Prospérité", description: "Valeur foncière moyenne d’une résidence ÷ revenu médian des ménages : environ combien d’années de revenu coûte une résidence (une moyenne divisée par une médiane).", derived: true }),
    F("rent_burden", "Loyer ÷ revenu", "pct", { unit: "loyer médian × 12 ÷ revenu médian", higher_is: "bad", source: src, group: "Prospérité", description: "Loyer médian × 12 ÷ revenu médian des ménages (un rapport de médianes, pas la part des locataires en difficulté)." }),
    F("unemployment", "Chômage", "pct", { unit: "chômeurs ÷ population active", higher_is: "bad", source: src, group: "Prospérité", description: `Chômeurs ÷ population active civile (${vintage}).` }),
    F("employed", "En emploi", "int", { unit: "résidents en emploi", source: src, description: `Personnes en emploi, selon leur lieu de résidence (${vintage}).` }),
    ...(nation.yields || []).filter((y) => y.unit !== "usd").map((y) => F(`y_${y.key}`, `${y.label} (personnes en emploi)`, "int", { unit: "personnes en emploi", source: src, group: "Rendements", description: y.description })),
  ];
  const rollupFields = () => counties ? [...ROLLUP.map((k) => {
    const f = counties.fields.find((x) => x.key === k);
    if (!f) return null;
    const approx = APPROX.has(k);
    return F(k, f.label + (approx ? " ≈" : ""), f.format, {
      unit: f.unit, higher_is: f.higher_is, source: f.source || "statcan_census_cd", group: groupOf(k), lens: COUNTY_LENS[k],
      description: k === "density" ? `Résidents ÷ superficie terrestre, additionnés sur les MRC membres (${countyVintage}).`
        : `${f.description} Agrégé à partir des MRC en moyenne pondérée par la population${approx ? " (approximation : pas le chiffre propre au territoire)" : ""}${f.source === "statcan_census_cd" || !f.source ? ` (${countyVintage})` : ""}.`,
      derived: true,
    });
  }), ...SUMS.flatMap(([n, p]) => {
    const fn = counties.fields.find((x) => x.key === n), fp = counties.fields.find((x) => x.key === p);
    if (!fn || !fp) return [];
    return [
      F(n, fn.label, fn.format, { unit: fn.unit, source: fn.source, group: groupOf(n), description: `${fn.description} Additionné sur les MRC membres (${countyVintage}).`, derived: true }),
      F(p, fp.label, fp.format, { unit: fp.unit, source: fp.source, group: groupOf(p), lens: COUNTY_LENS[p], description: `${fp.description} Effectifs additionnés sur les MRC membres ÷ leurs populations de base additionnées (${countyVintage}).`, derived: true }),
    ];
  })].filter(Boolean) : [];

  // --- roll-ups from counties -------------------------------------------------------------------------------------
  const roll = { states: new Map(), metros: new Map() };
  const cRows = [];
  if (counties) {
    const col = Object.fromEntries(counties.columns.map((k, j) => [k, j]));
    counties.rows.forEach((r, i) => cRows.push({ r, i }));
    const add = (map, key, r) => {
      if (key == null) return;
      let a = map.get(key);
      if (!a) map.set(key, (a = { pop: 0, land: 0, s: {}, wt: {}, n: {}, d: {}, dn: {}, dp: {}, zp: {} }));
      const pop = r[col.population];
      if (fin(pop)) a.pop += pop;
      if (fin(r[col.land_km2])) a.land += r[col.land_km2];
      for (const k of ROLLUP) {
        if (k === "density") continue;
        const v = r[col[k]];
        if (fin(v) && fin(pop) && pop > 0) {
          a.s[k] = (a.s[k] || 0) + v * pop;
          a.wt[k] = (a.wt[k] || 0) + pop;
        }
      }
      for (const [n, p] of SUMS) {
        if (col[n] == null) continue;
        const c = r[col[n]], s = col[p] != null ? r[col[p]] : null;
        if (!fin(c)) continue;
        a.n[n] = (a.n[n] || 0) + c;
        // A county with a zero count (share 0) has no implied base: it is estimated from its population at the
        // base-to-population ratio of the other counties (if every county is zero the share stays null, not 0).
        if (fin(s) && s > 0) {
          a.d[n] = (a.d[n] || 0) + c / s;
          a.dn[n] = (a.dn[n] || 0) + c;
          if (fin(pop)) a.dp[n] = (a.dp[n] || 0) + pop;
        } else if (c === 0 && fin(pop)) a.zp[n] = (a.zp[n] || 0) + pop;
      }
    };
    for (const { r } of cRows) {
      add(roll.states, r[col.state], r);
      add(roll.metros, r[col.cbsa], r);
    }
  }
  const rolled = (map, key) => {
    const a = map.get(key);
    const out = {};
    if (!a) return out;
    out.density = a.land > 0 ? a.pop / a.land : null;
    out.land_km2 = a.land || null;
    for (const k of ROLLUP) if (k !== "density") out[k] = a.wt[k] ? a.s[k] / a.wt[k] : null;
    for (const [n, p] of SUMS) {
      out[n] = a.n[n] ?? null;
      const zeroBase = a.zp[n] && a.dp[n] ? (a.zp[n] * a.d[n]) / a.dp[n] : 0;
      out[p] = a.d[n] > 0 ? a.dn[n] / (a.d[n] + zeroBase) : null;
    }
    return out;
  };

  const econValues = (o) => ({
    population: o.population ?? null,
    growth: o.growth ?? null,
    gdp: o.gdp ?? o.yields?.gold ?? null,
    gdp_pc: ratio(o.gdp ?? o.yields?.gold, o.population),
    median_income: o.median_income ?? null,
    median_rent: o.median_rent ?? null,
    home_value: o.home_value ?? null,
    affordability: ratio(o.home_value, o.median_income),
    rent_burden: o.rent_burden ?? null,
    unemployment: o.unemployment ?? null,
    employed: o.employed ?? null,
    ...Object.fromEntries((nation.yields || []).filter((y) => y.unit !== "usd").map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
  });

  // --- resources by place ---------------------------------------------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const mwByMetro = new Map();
  items.forEach((it) => {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value) || !it.cbsa) return;
    mwByMetro.set(it.cbsa, (mwByMetro.get(it.cbsa) || 0) + it.value);
  });

  // --- states ---------------------------------------------------------------------------------------------------
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, level: "states", ref: idx,
    v: {
      name: s.name, abbr: s.abbr, ...econValues(s), ...rolled(roll.states, s.abbr),
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
      energy_mw: s.energy ? s.energy.total : null,
    },
  }));
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: "part du territoire", source: "nrcan_landcover", group: "Territoire", description: `Part du territoire en ${LAND_LABEL[k].toLowerCase()} (moyenne sur les hexagones du territoire).`, lens: k === "forest" ? "forest" : k === "developed" ? "developed" : null }));
  const energyField = F("energy_mw", "Puissance cartographiée", "mw", { unit: "MW des sites cartographiés", source: "nrcan_wind", group: "Énergie", description: "Capacité des sites de production cartographiés comme ressources (centrales hydroélectriques et parcs éoliens, chaque type au-dessus de son seuil de taille) : pas la capacité de production totale." });
  const states_ = makeLevel({
    id: "states", label: "Régions", noun: "région",
    rows: stateRows,
    fields: [F("name", "Région", "text", { group: "Nom" }), ...econFields("statcan_industry"), ...rollupFields(), F("land_km2", "Superficie", "km2", { unit: "km²", source: "statcan_boundaries", group: "Territoire", derived: true }), ...landFields, energyField],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell, byKey) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- metros ---------------------------------------------------------------------------------------------------
  // CRA tax statistics (cities.json `earnings`): only cities have them, the CRA publishes no region or MRC level.
  const earnVintage = nation.earnings_vintage || "Agence du revenu du Canada";
  const earnValues = (c) => ({
    earn_employment: c.earnings?.average_employment ?? null,
    earn_total: c.earnings?.average_total ?? null,
    ...Object.fromEntries(EARN_MIX.map((s) => [`mix_${s.key}`, c.earnings?.mix?.[s.key] ?? null])),
  });
  const earnFields = [
    F("earn_employment", "Revenu d’emploi moyen", "usd", { unit: "$ par déclarant ayant un revenu d’emploi", higher_is: "good", source: "cra_sipr", group: "Revenus des déclarants", description: `Revenu d’emploi ÷ déclarants qui en ont un (${earnVintage}) : une moyenne, travail à temps partiel ou pour une partie de l’année compris, non un revenu médian. Peu stable dans les petites villes.` }),
    F("earn_total", "Revenu total moyen", "usd", { unit: "$ par déclaration", higher_is: "good", source: "cra_sipr", group: "Revenus des déclarants", description: `Revenu total ÷ toutes les déclarations (${earnVintage}) : une moyenne, qui comprend retraités et personnes sans emploi.` }),
    ...EARN_MIX.map((s) => F(`mix_${s.key}`, `Revenu : part « ${s.label.toLowerCase()} »`, "pct", { unit: "part du revenu total", source: "cra_sipr", group: "Revenus des déclarants", description: `Part du revenu total des déclarants venant de : ${s.what} (${earnVintage}). Les six parts ne totalisent pas tout à fait 100 % (arrondis, déductions).` })),
  ];
  const metroRows = cities.map((c) => ({
    key: c.id, name: c.name, sub: (c.states || []).join("–"), level: "metros", ref: c,
    v: {
      name: c.name, states: (c.states || []).join("–"), kind: c.metro === false ? "AR" : "RMR",
      ...econValues(c), ...earnValues(c), ...rolled(roll.metros, c.id), energy_mw: mwByMetro.get(c.id) ?? 0,
    },
  }));
  const metroByCity = new Map(metroRows.map((r) => [r.ref, r]));
  const metros = makeLevel({
    id: "metros", label: "Villes", noun: "ville",
    rows: metroRows,
    fields: [F("name", "Ville", "text", { group: "Nom" }), F("states", "Régions", "text", { group: "Nom" }), F("kind", "Type", "text", { group: "Nom", description: "Région métropolitaine de recensement (RMR, noyau urbain de 100 000 habitants et plus) ou agglomération de recensement (AR)." }), ...econFields("statcan_industry"), ...earnFields, ...rollupFields(), F("land_km2", "Superficie", "km2", { unit: "km²", source: "statcan_boundaries", group: "Territoire", derived: true }), energyField],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellMetro.get(cell); return c ? metroByCity.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- counties ---------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties) {
    const cols = counties.columns;
    const cityName = new Map(cities.map((c) => [c.id, c.name]));
    // counties.json carries the faith_tradition category id; tables and filters read better with its name.
    const tradName = new Map((app.lensById?.get("faith_tradition")?.categories || []).map((c) => [c.id, c.name]));
    const countyRows = cRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.metro = v.cbsa ? cityName.get(v.cbsa) || null : null;
      if (v.faith_tradition != null) v.faith_tradition = tradName.get(v.faith_tradition) || v.faith_tradition;
      return { key: v.geoid, name: shortCounty(v.name), full: v.name, sub: v.state, level: "counties", ref: i, v };
    });
    // counties.json rows follow world.json counties; map by geoid anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.counties || []).map((c, k) => [c.geoid, k]));
    for (const row of countyRows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(countyRows.map((r) => [r.ref, r]));
    // Counties smaller than a hex own no cell: counties.json `cell` (the hex nearest the county's centre) stands in.
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = counties.fields.filter((f) => f.key !== "cbsa" && f.key !== "geoid" && f.key !== "cell").map((f) => ({
      ...F(f.key, f.key === "name" ? "MRC" : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: COUNTY_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("metro", "Ville", "text", { group: "Nom", description: "La ville (RMR ou AR) à laquelle appartient la MRC, si elle figure sur la carte." }));
    counties_ = makeLevel({
      id: "counties", label: "MRC", noun: "MRC",
      rows: countyRows, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyOf[cell] >= 0 ? rowByWorld.get(countyOf[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // An MRC smaller than a hex owns no cell: frame its city instead, or open its region.
        if (!cells.length && row.v.cbsa) cells = cities.find((c) => c.id === row.v.cbsa)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const countiesOffMap = counties_ ? counties_.rows.filter((r) => !counties_.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, countyVintage, countiesOffMap,
    levels: { states: states_, metros, counties: counties_ },
    stateCells, countyCells, cellMetro, metroByCity,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** Shortens long names for tables and chart labels (legacy suffix rules kept; Quebec MRC names pass through unchanged). */
export function shortCounty(name) {
  return String(name || "").replace(/ County$/, " Co.").replace(/ Parish$/, " Par.");
}

function groupOf(k) {
  if (["population", "density", "median_age", "immigrants", "growth"].includes(k)) return "Population";
  if (["income", "home_value", "lowincome", "homeownership", "uninsured"].includes(k)) return "Prospérité";
  if (["bachelors"].includes(k)) return "Savoir";
  if (["cellular"].includes(k)) return "Vie quotidienne";
  if (["commute"].includes(k)) return "Vie quotidienne";
  if (["forest", "crop", "pasture", "developed", "land_km2"].includes(k)) return "Territoire";
  if (["name", "state", "metro"].includes(k)) return "Nom";
  if (["faith", "faith_tradition"].includes(k)) return "Foi";
  if (["amenities", "mhlth", "loneliness"].includes(k)) return "Bien-être";
  if (["disasters"].includes(k)) return "Risques";
  if (["veterans", "veterans_pct", "armed_forces", "armed_forces_pct"].includes(k)) return "Armée";
  return "Autre";
}

function makeLevel(def) {
  // A column no row has a value for (the Quebec sources do not carry it) is not offered.
  def.fields = def.fields.filter((f) => f.format === "text" || def.rows.some((r) => r.v[f.key] != null));
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

// --- fields from files that load on demand ------------------------------------------------------------------------
// extendData(data, names) loads the named files (military, districts, citizens) through app.loadData and adds their
// columns to the levels once per data model. Missing files (null) add nothing. Returns the loaded files by name.
const F4 = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "Autre", derived: !!o.derived });

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (n) => [n, await app.loadData(n).catch(() => null)])));
  data.extended ??= new Set();
  for (const n of names) {
    if (data.extended.has(n) || !files[n]) continue;
    data.extended.add(n);
    try {
      if (n === "military") extendMilitary(data, files[n]);
      if (n === "districts") extendDistricts(data, files[n]);
      if (n === "citizens") extendCitizens(data, files[n]);
    } catch (err) {
      console.error(`advisors: could not add the ${n} columns`, err);
    }
  }
  return files;
}

// TODO(quebecciv): no Quebec data yet (military, districts, citizens): the French text below is kept for when the files exist.
function extendMilitary(data, mil) {
  const { states, metros } = data.levels;
  const v = mil.vintage || {};
  const instBy = (k) => {
    const m = new Map();
    for (const it of mil.installations || []) if (it[k]) m.set(it[k], (m.get(it[k]) || 0) + 1);
    return m;
  };
  const byState = instBy("state"), byMetro = instBy("cbsa");
  const src = { personnel: "dmdc_personnel", spending: "oldcc_spending" };
  states.addFields([
    F4("mil_active", "Militaires actifs", "int", { unit: "personnes, par région d’affectation", source: src.personnel, group: "Armée", description: `Personnel en service actif de toutes les composantes, par région d’affectation (${v.personnel || "source"}). Exclut la plupart du personnel déployé ou en service temporaire.` }),
    F4("mil_guard_reserve", "Réserve", "int", { unit: "personnes", source: src.personnel, group: "Armée", description: `Membres de la Réserve par région (${v.personnel || "source"}).` }),
    F4("mil_civilian", "Civils de la Défense", "int", { unit: "personnes", source: src.personnel, group: "Armée", description: `Employés civils de la Défense par région d’affectation (${v.personnel || "source"}).` }),
    F4("def_spending", "Dépenses de défense", "money", { unit: "$ par année", source: src.spending, group: "Armée", description: `Contrats, subventions et masse salariale de la défense dans la région (${v.spending || "source"}). Les contrats suivent le lieu d’exécution, pas l’emplacement des bases.` }),
    F4("def_per_resident", "Défense, $ par habitant", "usd", { unit: "$ par résident", source: src.spending, group: "Armée", description: `Dépenses de défense ÷ résidents (${v.spending || "source"}).` }),
    F4("def_pct_gdp", "Défense, part du PIB", "pct", { unit: "du PIB de la région", source: src.spending, group: "Armée", description: `Dépenses de défense ÷ PIB de la région (${v.spending || "source"}).` }),
    F4("installations", "Installations", "int", { unit: "sites", source: "mirta", group: "Armée", description: `Installations de défense actives, semi-actives et sous garde dans la région (${v.installations || "source"}). Les tailles ne sont pas comparables : un site peut être un bureau ou un champ de tir.` }),
  ]);
  for (const r of states.rows) {
    const s = mil.states?.[r.key];
    const p = s?.personnel, sp = s?.spending;
    Object.assign(r.v, {
      mil_active: p?.active?.total ?? null, mil_guard_reserve: p?.guard_reserve?.total ?? null, mil_civilian: p?.civilian?.total ?? null,
      def_spending: sp?.total ?? null, def_per_resident: sp?.per_resident ?? null, def_pct_gdp: sp?.pct_gdp ?? null,
      installations: s ? byState.get(r.key) || 0 : null,
    });
  }
  metros.addFields([
    F4("encampment", "Garnison", "text", { source: "mirta", group: "Armée", description: `Forteresse ou garnison lorsque la ville satisfait à la règle du campement; vide sinon. ${mil.rules?.encampment || mil.rule || ""}` }),
    F4("installations", "Installations", "int", { unit: "sites", source: "mirta", group: "Armée", description: `Installations de défense situées dans les MRC membres de la ville (${v.installations || "source"}). Les tailles ne sont pas comparables.` }),
  ]);
  for (const r of metros.rows) {
    const c = mil.cities?.[r.key];
    r.v.encampment = c ? (c.tier === "fortress" ? "Forteresse" : "Garnison") + (c.naval ? " (navale)" : "") : null;
    r.v.installations = byMetro.get(r.key) || 0;
  }
}

function extendDistricts(data, d) {
  const { metros, counties } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  const vint = d.vintage || "source";
  const lb = (x) => (x?.lower_bound ? " (au moins)" : "");
  metros.addFields([
    F4("city_type", "Type de ville", "text", { source: "statcan_industry", group: "Districts", description: `L’insigne de la ville : nommé d’après son district le plus fort, selon sa spécialité lorsqu’elle atteint au moins 3 fois la part nationale des emplois (${vint}). Vide : aucun district ne passe (économie diversifiée).` }),
    F4("districts", "Districts", "text", { source: "statcan_industry", group: "Districts", description: `Districts industriels auxquels la ville est admissible, du plus fort au plus faible. ${d.rule?.text || ""}` }),
    F4("n_districts", "Nombre de districts", "int", { source: "statcan_industry", group: "Districts", description: "Nombre de districts qui satisfont à la règle (jusqu’à 5)." }),
    F4("qcew_jobs", "Personnes en emploi", "int", { unit: "personnes en emploi, selon leur lieu de résidence", source: "statcan_industry", group: "Districts", description: `Personnes en emploi de 15 ans et plus qui habitent dans la région métropolitaine ou l’agglomération (${vint}), arrondies à un multiple de 5.` }),
    F4("top_industry", "Secteur le plus spécialisé", "text", { source: "statcan_industry", group: "Districts", description: "Le secteur du SCIAN (parmi 20) ayant le quotient de localisation le plus élevé et au moins 200 personnes en emploi." }),
    F4("top_lq", "Son quotient de localisation", "lq", { unit: "× la part nationale des emplois", source: "statcan_industry", group: "Districts", description: "Quotient de localisation du secteur le plus spécialisé : sa part des emplois de la ville ÷ sa part des emplois du Québec." }),
  ]);
  for (const r of metros.rows) {
    const c = d.cities?.[r.key];
    const top = c?.top?.[0];
    Object.assign(r.v, {
      city_type: c?.badge?.label ?? null,
      districts: c ? (c.districts || []).map((x) => cat.get(x.id)?.name || x.id).join(", ") || null : null,
      n_districts: c ? (c.districts || []).length : null,
      qcew_jobs: c?.emp ?? null,
      top_industry: top ? `${d.industries?.[top.naics]?.title || top.naics}${lb(top)}` : null,
      top_lq: top?.lq ?? null,
    });
  }
  if (counties && d.counties) {
    counties.addFields([
      F4("districts", "Districts", "text", { source: "statcan_industry", group: "Districts", description: `Districts industriels auxquels la MRC est admissible, du plus fort au plus faible (${vint}). ${d.rule?.county_note || ""}` }),
      F4("qcew_jobs", "Personnes en emploi", "int", { unit: "personnes en emploi, selon leur lieu de résidence", source: "statcan_industry", group: "Districts", description: `Personnes en emploi de 15 ans et plus qui habitent dans la MRC (${vint}), arrondies à un multiple de 5.` }),
    ]);
    for (const r of counties.rows) {
      const c = d.counties[r.key];
      r.v.districts = c ? (c.districts || []).map((x) => cat.get(x[0])?.name || x[0]).join(", ") || null : null;
      r.v.qcew_jobs = c?.emp ?? null;
    }
  }
}

// Citizens: a few telling shares of each Census row (the City View draws the whole mix as person icons).
const CZ = [
  ["workforce", "executive", "Gestion"], ["workforce", "engineer", "Sciences naturelles et appliquées"], ["workforce", "healer", "Santé"],
  ["workforce", "service", "Vente et services"], ["workforce", "farmer", "Ressources naturelles et agriculture"], ["workforce", "builder", "Métiers et transport"],
  ["workforce", "maker", "Fabrication et services publics"],
  ["age", "child", "Enfants"], ["age", "young", "Jeunes adultes"], ["age", "elder", "Aînés 65+"],
  ["commute", "drove_alone", "Auto en solo"], ["commute", "transit", "Transport en commun"], ["commute", "walk", "Marche"], ["commute", "home", "Télétravail"],
  ["education", "graduate", "Études supérieures"],
  ["nativity", "non_immigrant", "Non-immigrants"], ["nativity", "immigrant_recent", "Immigrants de 2001 à 2021"], ["nativity", "non_permanent", "Résidents non permanents"],
  ["birthplace", "other_state", "Nés ailleurs au Canada"], ["birthplace", "foreign_born", "Nés à l’étranger (RMR)"],
];
function extendCitizens(data, cz) {
  const { metros } = data.levels;
  const vint = cz.vintage || "Recensement de 2021";
  const label = new Map(Object.entries(cz.groups || {}).flatMap(([row, list]) => list.map((g) => [`${row}.${g.key}`, g.label])));
  const rowDesc = cz.rows || {};
  const grp = { workforce: "Citoyens : travail", age: "Citoyens : âge", commute: "Citoyens : trajet", education: "Citoyens : scolarité", nativity: "Citoyens : origine", birthplace: "Citoyens : origine" };
  metros.addFields([
    ...CZ.map(([row, key, lbl]) => F4(`cz_${key}`, lbl, "pct", {
      unit: `part de ${(rowDesc[row] || row).toLowerCase()}`, source: "statcan_citizens", group: grp[row],
      description: `${label.get(`${row}.${key}`) || lbl} : part de ${(rowDesc[row] || row).toLowerCase()} (${vint}). Vide lorsque le territoire est absent de ce tableau.${row === "commute" ? " Parts des personnes en emploi, pas de tous les résidents." : ""}`,
    })),
    F4("cz_median_age", "Âge médian", "years", { unit: "ans", source: "statcan_citizens", group: grp.age, description: `Âge médian des résidents (${vint}) : la médiane propre au territoire, contrairement à l’agrégation des MRC.` }),
    F4("cz_immigrants", "Immigrants", "pct", { unit: "des résidents", source: "statcan_citizens", group: grp.nativity, description: `Part des résidents qui sont des immigrants (${vint}).` }),
    F4("cz_commute_minutes", "Durée moyenne du trajet", "minutes", { unit: "minutes", source: "statcan_citizens", group: grp.commute, description: `Durée moyenne du trajet vers le travail (${vint}), personnes ayant un lieu de travail habituel.` }),
    F4("cz_degree", "Baccalauréat ou plus", "pct", { unit: "des adultes de 25 ans et plus", source: "statcan_citizens", group: grp.education, description: `Adultes de 25 ans et plus titulaires d’un baccalauréat ou plus (${vint}).` }),
    F4("cz_specialist", "Citoyen le plus surreprésenté", "text", { source: "statcan_citizens", group: "Citoyens", description: `La catégorie la plus surreprésentée par rapport à la part nationale (au moins 1,5 fois). ${cz.rule?.text || ""}` }),
  ]);
  for (const r of metros.rows) {
    const c = cz.cities?.[r.key];
    for (const [row, key] of CZ) r.v[`cz_${key}`] = c?.[row]?.shares?.[key] ?? null;
    r.v.cz_median_age = c?.age?.median ?? null;
    r.v.cz_degree = c?.education?.bachelors_plus ?? null;
    r.v.cz_immigrants = c?.nativity?.immigrants ?? null;
    r.v.cz_commute_minutes = c?.commute?.avg_minutes ?? null;
    const sp = (c?.specialists || []).find((s) => s.ratio >= 1);
    r.v.cz_specialist = sp ? `${label.get(`${sp.row}.${sp.key}`) || sp.key} ×${String(+sp.ratio.toFixed(1)).replace(".", ",")}${c.reliable === false ? " (AR : approximatif)" : ""}` : null;
  }
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
