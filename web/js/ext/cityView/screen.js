// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// Citizens (figure rows from citizens.json), Districts (districts.json + military.json), Economy, Workforce,
// Resources and Compare. Plain HTML strings + inline SVG charts; render(el, model, handlers) fills `el`. The
// citizens and districts files load on demand (h.loadData) and fill their sections when they arrive.
import { dollars, esc, fixed, int, pct } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml } from "./districts.js";
import { EARN_MIX, EARN_MIN_RETURNS, earningsRanking } from "../../earnings.js";

const TABS = [
  ["citizens", "Citoyens", "pop"],
  ["districts", "Districts", "l-developed"],
  ["economy", "Économie", "y-gold"],
  ["workforce", "Emploi", "y-production"],
  ["resources", "Ressources", "resources"],
  ["compare", "Comparer", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${fixed(Math.abs(g * 100), d)}\u00a0%`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}\u00a0: n° ${rank} sur ${of} villes (RMR ou AR) (1 = plus élevé)`)}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = `Spécialisation\u00a0: cette part est ${fixed(lq, 2)}× celle du Québec`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${fixed(lq, 1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="Ouvrir ${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="Variation de la population ${yrs ? `${yrs[0]}–${yrs[1]}` : ""}, estimations de population de Statistique Canada. Québec\u00a0: ${signed(n.growth)}">${g >= 0 ? "▲" : "▼"} ${pct(Math.abs(g), 1)}${yrs ? ` <small>depuis ${yrs[0]}</small>` : ""}</span>`;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="Fermer la vue de la ville (Échap)" title="Retour à la carte (Échap)">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">Vue de la ville · ${c.metro === false ? "Agglomération (AR)" : "Région métropolitaine (RMR)"}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="Capitale nationale">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} Population</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} PIB${c.gdp_year ? ` ${c.gdp_year}` : ""}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">${money(perCap)} par personne</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="Rangs parmi ${cities.length} villes (RMR et AR)">
      ${rankBadge(r.population, N("population"), "Population")}
      ${rankBadge(r.gdp, N("gdp"), "PIB")}
      ${rankBadge(r.gdp_per_capita, N("gdp_per_capita"), "PIB / habitant")}
      ${rankBadge(r.growth, N("growth"), "Croissance", r.growth != null ? `Croissance\u00a0: n° ${r.growth} sur ${N("growth")} (1 = la plus forte croissance)` : "")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="Sections de la vue de la ville">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- citizens ------------------------------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  // sub: the small line beside the value; by default the national value, left out when there is none.
  const row = (ic, fb, label, v, us, fmt, better, max, sub = us != null ? `Québec ${fmt(us)}` : "", tick = us) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, tick, max ?? Math.max(v || 0, us || 0) * 1.35, better)}
    </div>`;
  // Employed residents: no national figure to set beside a count, so the share of residents (and the national share).
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const usEmpShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
  const empSub = empShare == null ? ""
    : `${pct(empShare)} des résidents${usEmpShare != null ? ` · Québec ${pct(usEmpShare)}` : ""}`;
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? `Sur la carte, chaque hexagone de la ville affiche <b>≈ les habitants</b> (densité de population de la MRC × superficie de l’hexagone, une estimation) et sa
       <b>principale occupation du sol</b> (part du sol de l’hexagone)${m.residentsSum > 0
        ? `. Ensemble, les ${m.tiles.length} hexagones comptent environ ${compact(m.residentsSum)} personnes selon cette estimation` : ""}.`
    : `Cette ville tient dans un seul hexagone de la carte (environ ${compact(m.hexArea)}${"\u00a0"}km²), affiché avec la ville.`;
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}Citoyens</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m, undefined)}</div>
    <h4 class="cv-h4">Population</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>Population ${series.length ? `${series[0].year}–${series.at(-1).year}` : ""}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: `Population de ${c.name} par année` })}
      <p class="cv-note">Estimations de population de Statistique Canada (1er juillet, limites du Recensement de 2021). Elles diffèrent légèrement du dénombrement du recensement ci-dessus.</p>
    </div>
    <div class="cv-stats">
      ${row("pop", "👥", "Personnes en emploi", c.employed, null, int, null, c.population, empSub, usEmpShare != null ? usEmpShare * c.population : null)}
      ${row("unemployment", "😐", "Taux de chômage", c.unemployment, n.unemployment, (x) => pct(x), "low")}
      ${/* TODO(quebecciv): no Quebec data yet (income, rent, home value, rent burden) */ ""}
      ${row("l-income", "💵", "Revenu médian des ménages", c.median_income, n.median_income, dollars, "high")}
      ${row("l-homeownership", "🔑", "Loyer médian / mois", c.median_rent, n.median_rent, dollars, null)}
      ${row("l-home", "🏠", "Valeur médiane des logements", c.home_value, n.home_value, dollars, null)}
      ${row(null, "⚖️", "Taux d’effort locatif (loyer ÷ revenu)", c.rent_burden, n.rent_burden, (x) => pct(x), "low")}
    </div>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
    <h4 class="cv-h4">MRC membres <span class="muted">(${(c.counties || []).length})</span></h4>
    <div class="cv-counties" data-counties><p class="muted cv-note">Chargement des MRC…</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

export function countiesTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">Tableau des MRC non disponible.</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">Aucune MRC pour cette ville.</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  const vint = data.vintage ? ` (${esc(data.vintage)})` : "";
  return `<div class="cv-ctable" role="table" aria-label="MRC membres">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">MRC</span><span role="columnheader">Habitants</span><span role="columnheader">/km²</span><span role="columnheader">Revenu</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${esc(r[col.name])} <small>${esc(r[col.state])}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${r[col.density] != null ? int(r[col.density]) : "–"}</span>
      <span role="cell">${money(r[col.income])}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">et ${rows.length - show.length} autre${rows.length - show.length === 1 ? "" : "s"}.</p>` : ""}
    <p class="cv-note">Statistique Canada${vint}.</p>
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}Districts</h3>
    <div data-districts>${districtsHtml(m, undefined, null)}</div>
  </section>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
/** Tax filers' income (CRA): mean employment income against Québec's, and where the income comes from. */
function earningsBlock(m) {
  const c = m.city, n = m.nation.nation, e = c.earnings, ne = n.earnings;
  const head = `<h4 class="cv-h4">Revenus des déclarants${e?.year ? ` <span class="muted">année d’imposition ${e.year}</span>` : ""}</h4>`;
  if (!e) return `${head}<p class="muted cv-note">Aucune donnée de l’Agence du revenu du Canada pour cette ville.</p>`;
  const ranking = earningsRanking(m.cityList);
  const rank = ranking.findIndex((x) => x.id === c.id) + 1;
  const stat = (ic, fb, label, v, us, sub) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : dollars(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, us, Math.max(v || 0, us || 0) * 1.35, "high")}
    </div>`;
  const usEmp = ne?.average_employment, usTot = ne?.average_total;
  const empSub = [rank ? `#${rank} sur ${ranking.length}` : "", usEmp != null ? `Québec ${dollars(usEmp)}` : ""].filter(Boolean).join(" · ");
  const share = (k) => e.mix?.[k];
  const segs = EARN_MIX.filter((s) => share(s.key) > 0).map((s) =>
    `<i style="flex:${share(s.key)};background:${esc(s.color)}" title="${esc(s.label)} : ${pct(share(s.key), 1)}${ne?.mix?.[s.key] != null ? ` (Québec ${pct(ne.mix[s.key], 1)})` : ""}"></i>`).join("");
  const legend = EARN_MIX.map((s) => `<span title="${esc(s.what)}"><i style="background:${esc(s.color)}"></i>${esc(s.label)}
    <small>${share(s.key) != null ? pct(share(s.key), 0) : "–"}${ne?.mix?.[s.key] != null ? ` · Québec ${pct(ne.mix[s.key], 0)}` : ""}</small></span>`).join("");
  const small = e.returns < EARN_MIN_RETURNS
    ? ` Petite ville (${int(e.returns)} déclarations) : ces moyennes sont peu stables, et la ville n’est pas classée.` : "";
  return `${head}
    <div class="cv-stats">
      ${stat("y-gold", "💼", "Revenu d’emploi moyen", e.average_employment, usEmp, empSub)}
      ${stat("l-income", "💵", "Revenu total moyen", e.average_total, usTot, usTot != null ? `Québec ${dollars(usTot)}` : "")}
    </div>
    <h4 class="cv-h4">D’où vient le revenu <span class="muted">part du revenu total</span></h4>
    <div class="cv-mix" role="img" aria-label="${esc(EARN_MIX.map((s) => `${s.label} ${share(s.key) != null ? pct(share(s.key), 0) : "–"}`).join(", "))}">${segs}</div>
    <div class="cv-mix-leg">${legend}</div>
    <p class="cv-note">${esc(m.nation.earnings_vintage || "Agence du revenu du Canada")}, déclarations de revenus des personnes qui habitent la ville
      (nombres arrondis à la dizaine, montants au millier). Ce sont des <b>moyennes</b> de déclarants, non des médianes : le revenu d’emploi moyen
      porte sur ceux qui en déclarent un, travail à temps partiel ou pour une partie de l’année compris. Ce n’est pas le revenu médian des
      ménages du recensement.${small}</p>`;
}

function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const usPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? "PIB" : y.label)}</div>
      ${rk != null ? `<div class="rk">#${rk} <small>sur ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  const gi = m.gdpInds;
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.natShare))) : 1;
  const gdpRow = (d) => d.undisclosed
    ? `<div class="cv-ind und" title="L’ISQ ne publie pas certaines données (confidentialité)\u00a0: ${esc(d.missing.map((k) => nat.industries?.[k] || k).join(", ") || "plusieurs industries")}. Il s’agit du PIB de la ville moins toutes les industries publiées.">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "?", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, "#7c8494", 0)}
    </div>`
    : `<div class="cv-ind" title="${esc(d.label)}\u00a0: ${money(d.value)} (${pct(d.share)} du PIB de la ville\u00a0; Québec ${pct(d.natShare)})${d.estimated ? ". Comprend une estimation là où la donnée n’est pas publiée." : ""}">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq)}</span>
      <span class="cv-ind-v">${d.estimated ? "≈" : ""}${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", d.natShare / maxShare)}
    </div>`;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}Économie</h3>
    <div class="cv-gdp">
      <div><span class="lbl">PIB${c.gdp_year ? ` (${c.gdp_year})` : ""}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>#${r.gdp} sur ${countOf(cities, "gdp")}</small>` : ""}</div>
      <div><span class="lbl">PIB par habitant</span><b>${money(perCap)}</b>${
        usPerCap ? `<small class="${perCap >= usPerCap ? "good" : "bad"}">Québec ${money(usPerCap)}</small>` : ""}</div>
      <div><span class="lbl">Part du PIB du Québec</span><b>${c.gdp != null && n.gdp ? pct(c.gdp / n.gdp, 2) : "–"}</b><small>${pct(c.population / n.population, 2)} de la population</small></div>
    </div>
    <h4 class="cv-h4">Rendements <span class="muted">rang parmi les villes</span></h4>
    <div class="cv-yields">${yields}</div>
    <h4 class="cv-h4">PIB par industrie <span class="muted">repère = part du Québec</span></h4>
    ${gi.length ? `<div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>Les ${gi.length} industries</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}`
      : `<p class="muted cv-note">Aucune ventilation par industrie pour cette ville.</p>`}
    <p class="cv-note">${esc(nat.gdp_vintage || "ISQ, PIB régional par industrie (2024, estimé)")}, dollars courants, selon le lieu de production; les parts sont celles du PIB total de la ville. ×N = part de l’industrie dans le PIB comparée à sa part dans le PIB du Québec.${
      gi.some((d) => d.estimated) ? " ≈ comprend une estimation là où la donnée n’est pas publiée." : ""}${
      gi.some((d) => d.undisclosed) ? " Non divulgué = PIB que l’ISQ ne publie pas pour des raisons de confidentialité." : ""}</p>
    ${earningsBlock(m)}
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(d.label)}: ${int(d.jobs)} résidents y travaillent (${pct(d.share)}\u00a0; Québec ${pct(d.natShare)})">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}Emploi</h3>
    <p class="cv-lead">Où travaillent les ${int(m.city.employed)} personnes en emploi de la ville, par industrie. <span class="cv-lq hi">×N</span> compare la part d’une industrie dans les emplois à sa part au Québec.</p>
    <div class="cv-blds">${cards || `<p class="muted cv-note">Aucune donnée sur les industries.</p>`}</div>
    <p class="cv-note">${esc(m.nation.vintage)}, industries des personnes qui habitent la ville (recensement). Voir aussi Districts.</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="Aller à ${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const cats = {};
  for (const s of m.sites) cats[s.type?.category || "other"] = (cats[s.type?.category || "other"] || 0) + 1;
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${m.sites.length} site${m.sites.length === 1 ? " cartographié" : "s cartographiés"}${
      mw ? ` · ${mw >= 1000 ? `${fixed(mw / 1000, 1)}${"\u00a0"}GW` : `${Math.round(mw)}${"\u00a0"}MW`} de capacité de production cartographiée` : ""}. Cliquer sur un site pour s’y rendre.</p>`
    : `<p class="muted cv-note">Aucun site de ressources cartographié dans cette ville. Seuls les grands sites sont cartographiés (chaque type a un seuil de taille).</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}Ressources</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">Sites dont le centre de l’hexagone se trouve dans une MRC de la ville. Sites cartographiés seulement, non la capacité totale de la ville.</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["Population", (c) => c.population, (v) => popShort(v)],
    ["PIB / hab.", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money],
    ["Revenu", (c) => c.median_income, money],
    ["Croissance", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
  housing: [
    ["Valeur logement", (c) => c.home_value, money],
    ["Loyer / mois", (c) => c.median_rent, (v) => (v == null ? "–" : dollars(v))],
    ["Taux d’effort", (c) => c.rent_burden, (v) => pct(v, 0)],
    ["Chômage", (c) => c.unemployment, (v) => pct(v)],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)} et ses villes comparables">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">Ville</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="Ouvrir ${esc(c.full || c.name)} dans la vue de la ville">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}Comparer</h3>
    <p class="cv-lead">Les ${m.peers.length} villes les plus proches par la population. Cliquer sur l’une d’elles pour l’ouvrir.</p>
    <div class="cv-seg" role="group" aria-label="Indicateurs">
      <button type="button" data-set="size" aria-pressed="true">Taille et richesse</button>
      <button type="button" data-set="housing" aria-pressed="false">Logement et emploi</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">Sources\u00a0: ${esc(nat.vintage)}${nat.gdp_vintage ? `; PIB\u00a0: ${esc(nat.gdp_vintage)}` : ""}; Statistique Canada, estimations de population
    au 1er juillet. Les rangs portent sur les ${m.cityList.length} villes (RMR et AR) de la carte.
    <a href="#" data-pedia>Almanach ›</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // Citizens and districts arrive with their files (each loaded once, on demand).
  const czHost = el.querySelector("[data-citizens]");
  Promise.resolve(h.loadData?.("citizens")).then((data) => {
    if (!czHost.isConnected) return;
    czHost.innerHTML = citizensHtml(m, data ?? null);
    mountCitizens(czHost, m, data);
  }, () => { if (czHost.isConnected) czHost.innerHTML = citizensHtml(m, null); });
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.all([h.loadData?.("districts"), null]).then(([dd, mil]) => { // no military.json for Quebec: mil stays null
    if (!dHost.isConnected) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null, mil ?? null);
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    h.onDistricts?.(dd ? cityDistricts(dd, mil, m.city.id) : []);
  }, () => { if (dHost.isConnected) dHost.innerHTML = districtsHtml(m, null, null); });

  // Member counties arrive with counties.json (loaded once, on demand).
  const host = el.querySelector("[data-counties]");
  Promise.resolve(h.loadCounties()).then((data) => {
    if (host.isConnected) host.innerHTML = countiesTable(m, data);
  }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">Tableau des MRC non disponible.</p>`; });
}
