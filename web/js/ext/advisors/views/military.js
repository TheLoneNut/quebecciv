// TODO(quebecciv): no Quebec data yet (military)
// Military advisor ("General"): DoD installations and ranges (MIRTA), troops by state (DMDC), defense dollars by state
// (OLDCC), garrison metros, and veterans and armed-forces residents by county (ACS, counties.json).
import { esc, fin, el as mk } from "../core/util.js";
import { int, pct, money, count3, dollars } from "../core/fmt.js";
import { stackedBars, sizeLegend, swatchLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { rowsHighlight, extendData } from "../core/data.js";
import { countyLens, stateLens } from "../core/lenses.js";
import { frameBox, focusPoint } from "../core/frame.js";

// Original colours per component (branch hues; reserve = lighter, Guard = gold tones).
const COMP_COLOR = {
  army: "#7d9a46", navy: "#3f6fc2", air_force: "#6fb3e0", marines: "#c24a3e",
  army_reserve: "#a8bd78", navy_reserve: "#8aa6db", air_force_reserve: "#a9d3ee", marine_reserve: "#e08f86",
  army_guard: "#d6b04a", air_guard: "#e6cf86", other: "#9a9aa8",
};
const COMP_SHORT = {
  army: "Armée", navy: "Marine", air_force: "Aviation", marines: "Fus. marins", army_reserve: "Rés. armée", navy_reserve: "Rés. marine",
  air_force_reserve: "Rés. aviation", marine_reserve: "Rés. fus. marins", army_guard: "Garde armée", air_guard: "Garde aérienne", other: "Autre défense",
};
const COMP_GROUPS = [
  { id: "active", label: "Force régulière", ids: ["army", "navy", "air_force", "marines"] },
  { id: "reserve", label: "Réserve", ids: ["army_reserve", "navy_reserve", "air_force_reserve", "marine_reserve"] },
  { id: "guard", label: "Garde", ids: ["army_guard", "air_guard"] },
  { id: "other", label: "Autre", ids: ["other"] },
];
const TIER_LABEL = { major: "Majeure", base: "Base", site: "Site" };
const AREA_CAP = 3000; // km²: circles stop growing here (a few ranges are 10,000 km²+)
const STEEL_RAMP = ["#141b26", "#2a3a52", "#46627f", "#6f91ad", "#a9c3d6", "#eef4f8"];
const SPEND_RAMP = ["#1b1410", "#3e2a1c", "#6e4626", "#a66f34", "#d9a457", "#f8e2a6"];

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  await extendData(data, ["military"]);
  const mil = app.data.military;
  if (!mil) {
    el.innerHTML = `<p class="adv-empty pad">Les données militaires ne sont pas encore disponibles pour le Québec : le Général n'a rien à rapporter.</p>`;
    return {};
  }
  const { states: stLevel, metros, counties } = data.levels;
  const comps = (mil.components || []).map((c) => ({ ...c, color: COMP_COLOR[c.id] || "#9a9aa8", short: COMP_SHORT[c.id] || c.name }));
  const compById = new Map(comps.map((c) => [c.id, c]));
  const insts = (mil.installations || []).map((it, i) => ({ ...it, key: it.id || String(i) }));
  const instByKey = new Map(insts.map((it) => [it.key, it]));
  const nat = mil.national || {};
  const vint = mil.vintage || {};
  const stateIdx = (abbr) => stLevel.byKey.get(abbr)?.ref ?? null;
  const stateName = (abbr) => stLevel.byKey.get(abbr)?.name || STATE_NAMES[abbr] || abbr;
  const instCells = (it) => (it.cells && it.cells.length ? it.cells : it.cell != null ? [it.cell] : []);
  // cell → the installation boundaries covering it (largest first), for map → dashboard.
  const cellInst = new Map();
  for (const it of insts) for (const c of it.cells || []) if (!cellInst.has(c)) cellInst.set(c, it);
  const cellRange = new Map();
  for (const r of mil.ranges || []) for (const c of r.cells || []) if (!cellRange.has(c)) cellRange.set(c, r);

  const st = { comps: new Set(comps.map((c) => c.id)), tier: "big", state: null };

  // --- headline -------------------------------------------------------------------------------------------------
  const P = nat.personnel || {}, S = nat.spending || {};
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Force régulière", value: count3(P.active?.total), sub: `+ ${count3(P.guard_reserve?.total)} en réserve`, color: "#a9c3d6" },
    { label: "Dépenses de défense", value: money(S.total), sub: `${pct(S.pct_gdp)} du PIB · ${esc(vint.spending || "")}` },
    { label: "Vétérans", value: count3(nat.veterans), sub: "civils adultes" },
  ]) + `<p class="adv-callout">Aucun effectif n'est publié par base : la carte les dimensionne selon le territoire à l'intérieur de leurs limites. Les effectifs ci-dessous sont par région.</p>`);

  // --- map colour -----------------------------------------------------------------------------------------------
  const mapRow = mk("div", "adv-sec adv-mapsec");
  el.appendChild(mapRow);
  const afLens = () => countyLens(data, "armed_forces_pct", {
    name: "Résidents des forces armées", emoji: "🎖️", ramp: STEEL_RAMP,
    description: "Militaires en service parmi les résidents adultes, par MRC, comptés à leur lieu de résidence. Chaque hexagone prend la MRC située en son centre.",
  });
  const perResLens = () => stateLens(data, "def-per-resident", (abbr) => mil.states?.[abbr]?.spending?.per_resident ?? null, {
    name: "Défense ($ par habitant)", emoji: "💵", format: "usd", unit: "$ par habitant", ramp: SPEND_RAMP, source: "oldcc_spending",
    description: `Contrats, subventions et masse salariale de la défense par habitant, par région (${vint.spending || ""}). Les contrats suivent le lieu d'exécution.`,
  });
  mapPicker(ctx, mapRow, {
    value: "terrain",
    options: [
      { value: "terrain", label: "Relief", lens: () => null },
      ...(app.lensById?.get("veterans") ? [{ value: "veterans", label: "Vétérans", lens: () => "veterans" }] : []),
      ...(counties ? [{ value: "af", label: "Militaires chez eux", lens: afLens }] : []),
      { value: "dollars", label: "$ par habitant", lens: perResLens },
    ],
  });

  // --- installations --------------------------------------------------------------------------------------------
  const iBody = section(el, {
    title: "Installations", kicker: esc(vint.installations || "Défense"),
    note: `Chaque site actif de la défense : l'aire du cercle suit le territoire à l'intérieur de ses limites (plafonnée à ${int(AREA_CAP)} km²; les sites sans limites sont des points). ${esc(mil.rules?.tier || "")}`,
  });
  const counts = new Map();
  for (const it of insts) counts.set(it.component, (counts.get(it.component) || 0) + 1);
  const compChips = chips(iBody, {
    label: "Composantes",
    items: comps.filter((c) => counts.get(c.id)).map((c) => ({ key: c.id, label: c.short, color: c.color, count: counts.get(c.id) })),
    onChange: (on) => { st.comps = on; apply(); },
  });
  const qRow = mk("div", "adv-row");
  qRow.innerHTML = COMP_GROUPS.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(g.label)}</button>`).join("") + `<button type="button" class="adv-mini" data-g="all">Tout</button>`;
  iBody.appendChild(qRow);
  qRow.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.comps = g === "all" ? new Set(comps.map((c) => c.id)) : new Set(COMP_GROUPS.find((x) => x.id === g).ids);
    compChips.set(st.comps);
    apply();
  });
  const tRow = mk("div", "adv-row");
  iBody.appendChild(tRow);
  segmented(tRow, {
    label: "Taille", value: st.tier,
    options: [{ value: "major", label: "Majeures" }, { value: "big", label: "Majeures et bases" }, { value: "all", label: "Tous les sites" }],
    onChange: (v) => { st.tier = v; apply(); },
  });
  const stateChip = mk("div", "adv-row adv-filterbar");
  iBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legend = mk("div");
  legend.innerHTML = sizeLegend([100, 1000, AREA_CAP], (v) => 14 * Math.sqrt(v / AREA_CAP), (v) => `${int(v)} km²`, "Aire du cercle = territoire à l'intérieur des limites");
  iBody.appendChild(legend);
  const instTable = createTable(iBody, {
    caption: "Installations de la défense", search: "Rechercher une installation, une région", rank: true, maxHeight: 280,
    searchText: (r) => `${r.name} ${r.state} ${compById.get(r.component)?.name || ""}`,
    columns: [
      { key: "name", label: "Installation", align: "l", width: "minmax(0,1.9fr)", value: (r) => r.name, html: (r) => `<i class="dot" style="background:${esc(compById.get(r.component)?.color || "#999")}"></i>${esc(r.name)}${r.joint ? ` <span class="sub">interarmées</span>` : ""}`, tip: (r) => `${r.name} · ${compById.get(r.component)?.name || r.component}${r.status !== "act" ? ` · ${STATUS[r.status] || r.status}` : ""}` },
      { key: "component", label: "Armée", align: "l", width: "minmax(0,.9fr)", hideBelow: 400, value: (r) => compById.get(r.component)?.short, text: (r) => compById.get(r.component)?.short || r.component },
      { key: "tier", label: "Niveau", align: "l", width: "46px", value: (r) => ({ major: 0, base: 1, site: 2 })[r.tier], text: (r) => TIER_LABEL[r.tier] || r.tier },
      { key: "state", label: "Rég.", align: "l", width: "40px", value: (r) => r.state, text: (r) => r.state || "–" },
      { key: "area", label: "Aire", width: "minmax(0,.8fr)", value: (r) => r.area_km2, text: (r) => (fin(r.area_km2) ? `${count3(r.area_km2)} km²` : "–"), title: "Territoire à l'intérieur des limites (vide : aucune limite publiée)" },
    ],
    rows: [], sort: { key: "area", dir: "desc" },
    onHover: (r) => {
      link.hover(r ? { cells: new Set(instCells(r)), label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function flyTo(r) {
    if (r.cells && r.cells.length > 2) {
      const b = app.highlightBounds({ cells: new Set(r.cells) });
      if (b) return frameBox(app, b, { pad: 60, maxScale: 3 });
    }
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3)));
  }

  // --- by state -------------------------------------------------------------------------------------------------
  const sBody = section(el, {
    title: "Effectifs et dollars par région",
    note: `Effectifs par région d'affectation (${esc(vint.personnel || "")}); dépenses par lieu d'exécution (${esc(vint.spending || "")}). Cliquez sur une région pour voir le détail et y filtrer les bases.`,
  });
  const sCtl = mk("div", "adv-row");
  sBody.appendChild(sCtl);
  let metric = "troops", showAll = false;
  segmented(sCtl, {
    label: "Mesure", value: metric,
    options: [{ value: "troops", label: "Effectifs" }, { value: "dollars", label: "Dollars" }, { value: "perres", label: "Par habitant" }, { value: "gdp", label: "% du PIB" }],
    onChange: (v) => { metric = v; drawStates(); },
  });
  const allBtn = mk("button", "adv-mini");
  allBtn.type = "button";
  sCtl.appendChild(allBtn);
  allBtn.addEventListener("click", () => { showAll = !showAll; drawStates(); });
  const sHost = mk("div");
  sBody.appendChild(sHost);
  const sLegend = mk("div");
  sBody.appendChild(sLegend);
  const detail = mk("div", "adv-detail");
  sBody.appendChild(detail);
  let stacks = null;
  const METRICS = {
    troops: {
      keys: [{ key: "active", label: "Force régulière", color: "#6f91ad" }, { key: "guard", label: "Réserve", color: "#d6b04a" }, { key: "civ", label: "Civils de la défense", color: "#9a9aa8" }],
      parts: (s) => ({ active: s.personnel?.active?.total, guard: s.personnel?.guard_reserve?.total, civ: s.personnel?.civilian?.total }),
      total: (s) => s.personnel?.total, fmt: count3,
    },
    dollars: {
      keys: [{ key: "contracts", label: "Contrats", color: "#d9a457" }, { key: "payroll", label: "Masse salariale", color: "#6f91ad" }, { key: "grants", label: "Subventions", color: "#8fcbb8" }],
      parts: (s) => ({ contracts: s.spending?.contracts, payroll: s.spending?.payroll, grants: s.spending?.grants }),
      total: (s) => s.spending?.total, fmt: money,
    },
    perres: { keys: [{ key: "v", label: "$ par habitant", color: "#d9a457" }], parts: (s) => ({ v: s.spending?.per_resident }), total: (s) => s.spending?.per_resident, fmt: dollars },
    gdp: { keys: [{ key: "v", label: "Part du PIB de la région", color: "#c46a4f" }], parts: (s) => ({ v: s.spending?.pct_gdp }), total: (s) => s.spending?.pct_gdp, fmt: (v) => pct(v) },
  };
  const milStates = Object.entries(mil.states || {}).filter(([, s]) => s);
  function drawStates() {
    const M = METRICS[metric];
    const rows = milStates
      .map(([abbr, s]) => ({ key: abbr, label: stateName(abbr), sub: stateIdx(abbr) == null ? "hors carte" : "", parts: M.parts(s), total: M.total(s), text: M.fmt(M.total(s)) }))
      .filter((r) => fin(r.total))
      .sort((a, b) => b.total - a.total);
    const shown = showAll ? rows : rows.slice(0, 15);
    allBtn.textContent = showAll ? "15 premières" : `Toutes (${rows.length})`;
    sHost.innerHTML = "";
    stacks = stackedBars(sHost, {
      rows: shown, keys: M.keys, fmt: (v) => M.fmt(v), ariaLabel: "Défense par région",
      onHover: (x) => {
        if (!x) return link.hover(null);
        const i = stateIdx(x.row.key);
        link.hover(i != null ? { states: new Set([i]), dimOthers: true, label: x.row.label } : null);
      },
      onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
    });
    if (st.state) stacks.setSelected(st.state);
    sLegend.innerHTML = M.keys.length > 1 ? swatchLegend(M.keys) : "";
  }

  function drawDetail() {
    const abbr = st.state;
    const s = abbr ? mil.states?.[abbr] : null;
    if (!abbr) { detail.innerHTML = ""; return; }
    if (!s) { detail.innerHTML = `<p class="adv-empty">Aucun chiffre de défense pour ${esc(stateName(abbr))}.</p>`; return; }
    const p = s.personnel, sp = s.spending;
    const branch = p ? [["Armée", p.active?.army], ["Marine", p.active?.navy], ["Fusiliers marins", p.active?.marines], ["Aviation", p.active?.air_force], ["Force spatiale", p.active?.space_force], ["Garde côtière", p.active?.coast_guard]] : [];
    const nInst = insts.filter((it) => it.state === abbr).length;
    detail.innerHTML = `<div class="adv-card-detail">
      <h4 class="adv-h4">${esc(stateName(abbr))}</h4>
      ${tiles([
        { label: "Force régulière", value: p ? int(p.active?.total) : "–", sub: p ? `${int(p.guard_reserve?.total)} en réserve` : "aucun chiffre" },
        { label: "Défense ($)", value: sp ? money(sp.total) : "–", sub: sp ? `${pct(sp.pct_gdp)} du PIB · ${dollars(sp.per_resident)}/habitant` : "aucun chiffre" },
        { label: "Installations", value: int(nInst), sub: "sites rattachés ici" },
      ])}
      ${p ? `<p class="adv-note"><b>Force régulière par armée :</b> ${branch.filter(([, v]) => fin(v) && v > 0).map(([k, v]) => `${esc(k)} ${int(v)}`).join(" · ")}. Civils de la défense : ${int(p.civilian?.total)}.</p>` : ""}
      ${sp ? `<p class="adv-note"><b>Destination des fonds :</b> contrats ${money(sp.contracts)}, masse salariale ${money(sp.payroll)}, subventions ${money(sp.grants)}.</p>` : ""}
      ${sp?.top_vendors?.length ? `<p class="adv-note"><b>Principaux fournisseurs :</b> ${sp.top_vendors.map((v) => `${esc(v.name)} ${money(v.contracts)}`).join(" · ")}</p>` : ""}
      ${sp?.top_counties?.length ? `<h4 class="adv-h4">Contrats par MRC</h4><div class="adv-chiplist">${sp.top_counties.map((c, i) => `<button type="button" class="adv-mini" data-county="${i}"${c.county ? "" : " disabled title=\"Pas une MRC sur la carte\""}>${esc(c.name)} <b>${money(c.contracts)}</b></button>`).join("")}</div>` : ""}
    </div>`;
    detail.querySelectorAll("[data-county]").forEach((b) => {
      const c = sp.top_counties[+b.dataset.county];
      const row = c.county ? counties?.byKey.get(c.county) : null;
      if (!row) return;
      b.addEventListener("pointerenter", () => link.hover(rowsHighlight(counties, [row])));
      b.addEventListener("pointerleave", () => link.hover(null));
      b.addEventListener("click", () => counties.focus(row));
    });
  }

  // --- garrisons ------------------------------------------------------------------------------------------------
  const gBody = section(el, {
    title: "Villes de garnison",
    note: `${esc(mil.rules?.encampment || mil.rule || "")}`,
  });
  const garrisons = Object.entries(mil.cities || {}).map(([id, c]) => ({ ...c, key: id, row: metros.byKey.get(id) })).filter((g) => g.row);
  const gTable = createTable(gBody, {
    caption: "Villes de garnison", rank: true, maxHeight: 250, search: "Rechercher une ville",
    searchText: (g) => g.row.name,
    columns: [
      { key: "name", label: "Ville", align: "l", width: "minmax(0,1.8fr)", value: (g) => g.row.name, html: (g) => `${esc(g.row.name)} <span class="sub">${esc(g.row.sub)}</span>`, tip: (g) => `${g.row.name}: ${(g.installations || []).map((id) => instByKey.get(id)?.name || id).join(", ")}` },
      { key: "tier", label: "Niveau", align: "l", width: "minmax(0,.8fr)", value: (g) => (g.tier === "fortress" ? 0 : 1), text: (g) => `${g.tier === "fortress" ? "Forteresse" : "Garnison"}${g.naval ? " ⚓" : ""}` },
      { key: "af", label: "En uniforme", value: (g) => g.armed_forces, text: (g) => count3(g.armed_forces), title: "Résidents des forces armées (à leur lieu de résidence)" },
      { key: "share", label: "Part", value: (g) => g.share, text: (g) => pct(g.share), title: "Part des résidents adultes en service actif", bar: { max: Math.max(...garrisons.map((g) => g.share || 0), 0.01), color: "rgba(135,150,171,.35)" } },
    ],
    rows: garrisons, sort: { key: "share", dir: "desc" },
    onHover: (g) => link.hover(g ? rowsHighlight(metros, [g.row]) : null),
    onClick: (g) => metros.focus(g.row),
  });
  gBody.insertAdjacentHTML("beforeend", `<p class="adv-note">⚓ navale : les installations de la marine et des fusiliers marins de la ville l'emportent sur celles de l'armée et de l'aviation (une installation majeure compte pour 4, une base pour 1). Une grande ville ne se qualifie sur les effectifs que si au moins 2 000 résidents et 0,3 % de ses résidents adultes servent : voir la colonne Part.</p>`);

  // --- ranges ---------------------------------------------------------------------------------------------------
  const rBody = section(el, { title: "Champs de tir et terrains réservés", note: esc(mil.rules?.ranges || "") });
  const ranges = (mil.ranges || []).map((r) => ({ ...r, key: r.id }));
  const rTable = createTable(rBody, {
    caption: "Plus grands champs de tir militaires", rank: true, maxHeight: 240,
    columns: [
      { key: "name", label: "Champ de tir", align: "l", width: "minmax(0,2fr)", value: (r) => r.name, html: (r) => `<i class="dot" style="background:${esc(compById.get(r.component)?.color || "#999")}"></i>${esc(r.name)}` },
      { key: "state", label: "Rég.", align: "l", width: "40px", value: (r) => r.state, text: (r) => r.state || "–" },
      { key: "area", label: "Aire", width: "minmax(0,.9fr)", value: (r) => r.area_km2, text: (r) => `${count3(r.area_km2)} km²`, bar: { max: Math.max(...ranges.map((r) => r.area_km2 || 0), 1), color: "rgba(194,74,62,.3)" } },
    ],
    rows: ranges, sort: { key: "area", dir: "desc" },
    onHover: (r) => link.hover(r ? { cells: new Set(r.cells || []), dimOthers: true, color: "#f09a7f", label: r.name } : null),
    onClick: (r) => { const b = app.highlightBounds({ cells: new Set(r.cells || []) }); if (b) frameBox(app, b, { pad: 60, maxScale: 2.6 }); },
  });

  // --- veterans -------------------------------------------------------------------------------------------------
  const vBody = section(el, {
    title: "Vétérans et militaires chez eux",
    note: `Vétérans civils adultes et résidents en service actif, comptés à leur lieu de résidence (${esc(vint.acs || data.countyVintage)}). Les parts des régions et des villes sont la somme des effectifs ÷ la somme des bases de leurs MRC.`,
  });
  let vLevel = "states";
  const vCtl = mk("div", "adv-row");
  vBody.appendChild(vCtl);
  segmented(vCtl, {
    label: "Territoires", value: vLevel,
    options: [{ value: "states", label: "Régions" }, { value: "metros", label: "Villes" }, ...(counties ? [{ value: "counties", label: "MRC" }] : [])],
    onChange: (v) => { vLevel = v; vTable.setRows(vRows()); },
  });
  const vRows = () => data.levels[vLevel].rows.filter((r) => fin(r.v.veterans_pct) && (vLevel !== "counties" || (r.v.population || 0) >= 10000));
  const vTable = createTable(vBody, {
    caption: "Vétérans et forces armées", rank: true, maxHeight: 260, search: "Rechercher un territoire",
    columns: [
      { key: "name", label: "Territoire", align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `${esc(r.name)}${r.level !== "states" && r.sub ? ` <span class="sub">${esc(r.sub)}</span>` : ""}` },
      { key: "veterans", label: "Vétérans", value: (r) => r.v.veterans, text: (r) => count3(r.v.veterans) },
      { key: "veterans_pct", label: "Part", value: (r) => r.v.veterans_pct, text: (r) => pct(r.v.veterans_pct), bar: { max: 0.2, color: "rgba(135,150,171,.35)" }, title: "Vétérans parmi les civils adultes" },
      { key: "armed_forces_pct", label: "En uniforme", value: (r) => r.v.armed_forces_pct, text: (r) => pct(r.v.armed_forces_pct), title: "Service actif parmi les résidents adultes" },
    ],
    rows: vRows(), sort: { key: "veterans_pct", dir: "desc" },
    onHover: (r) => link.hover(r ? rowsHighlight(data.levels[vLevel], [r]) : null),
    onClick: (r) => data.levels[vLevel].focus(r),
  });
  vBody.insertAdjacentHTML("beforeend", `<p class="adv-note">Seulement les MRC de 10 000 habitants et plus (les estimations des petites MRC sont instables).</p>`);

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, mil.sources || ["mirta", "dmdc_personnel", "oldcc_spending", "statcan_census_cd"], [
    esc(mil.caveats || ""),
    `Effectifs : ${esc(vint.personnel || "")}; dépenses : ${esc(vint.spending || "")}, la plus récente édition publiée. Ce sont des années différentes.`,
    "Les niveaux d'installation viennent de l'aire des limites et de la composante, jamais des effectifs : un champ de tir « majeur » peut compter peu de gens, un petit quartier général beaucoup.",
    "Quelques sites peuvent être rattachés à une région inattendue : le tableau garde la région de la source; les champs de tir utilisent la région qui contient la plupart de leurs hexagones.",
    "Certaines entités figurent dans les graphiques par région, mais pas sur la carte.",
  ].filter(Boolean)));

  // --- map ------------------------------------------------------------------------------------------------------
  const bubbles = ctx.bubbles("bases", {
    rMax: 14, minR: 2.6, alpha: 0.6,
    tip: (b) => {
      const it = b.it, c = compById.get(it.component);
      return `<b>${esc(it.name)}</b><br>${esc(c?.name || it.component)} · ${esc(TIER_LABEL[it.tier] || it.tier)}${fin(it.area_km2) ? ` · ${count3(it.area_km2)} km²` : ""}${it.state ? ` · ${esc(it.state)}` : ""}${it.status !== "act" ? `<br><span class="sub">${esc(STATUS[it.status] || it.status)}</span>` : ""}`;
    },
    onHover: (b) => {
      instTable.setHot(b ? b.key : null);
      link.hover(b && b.it.cells?.length ? { cells: new Set(b.it.cells), noBeacon: true } : null);
    },
    onClick: (b) => { instTable.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return insts.filter((it) => st.comps.has(it.component) && (st.tier === "all" || it.tier === "major" || (st.tier === "big" && it.tier === "base")) && (!st.state || it.state === st.state));
  }
  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks?.setSelected(abbr);
    if (!abbr) stacks?.setSelected(null);
    apply();
    drawDetail();
    const i = abbr ? stateIdx(abbr) : null;
    if (i != null && fly) {
      const b = app.highlightBounds({ states: new Set([i]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }
  function apply() {
    const vis = visible();
    instTable.setRows(vis);
    bubbles.set(vis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: fin(it.area_km2) ? Math.min(AREA_CAP, it.area_km2) : 0, color: compById.get(it.component)?.color || "#999", it })), { vMax: AREA_CAP });
    const i = st.state ? stateIdx(st.state) : null;
    link.base(i != null ? { states: new Set([i]), dimOthers: true } : null);
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">Région : <b>${esc(stateName(st.state))}</b> · ${int(vis.length)} sites<button type="button" data-clear-state aria-label="Retirer le filtre de région">✕</button></span>`
      : "";
  }
  drawStates();
  apply();

  return {
    onMapHover(h) {
      const owner = h.cell >= 0 ? app.w.raw.owner[h.cell] : -1;
      const abbr = owner >= 0 ? stLevel.rows[owner]?.key : null;
      stacks?.setHot(abbr || null);
      const r = h.cell >= 0 ? cellRange.get(h.cell) : null;
      rTable.setHot(r ? r.id : null, !!r);
      // A fort or range drawn by the map-art layer names its record; otherwise the boundary under the pointer.
      const inst = h.item?.kind === "fort" ? instByKey.get(h.item.data?.id) : h.cell >= 0 ? cellInst.get(h.cell) : null;
      if (inst) instTable.setHot(inst.key);
      if (h.item?.kind === "range") rTable.setHot(h.item.data?.id ?? null);
      const m = h.cell >= 0 ? metros.rowAtCell(h.cell) : null;
      gTable.setHot(m && mil.cities?.[m.key] ? m.key : null, false);
      const vr = h.cell >= 0 ? data.levels[vLevel]?.rowAtCell(h.cell) : null;
      vTable.setHot(vr ? vr.key : null, false);
    },
    onMapClick(ev) {
      const fort = ev.item?.kind === "fort" ? instByKey.get(ev.item.data?.id) : null;
      if (fort) { instTable.setHot(fort.key); flyTo(fort); return true; }
      // A click on a state (not a city) filters the General's view to it; a second click clears it.
      if (ev.city || ev.state == null) return false;
      const abbr = stLevel.rows[ev.state]?.key;
      if (!abbr) return false;
      setState(st.state === abbr ? null : abbr);
      return true;
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
  };
}

const STATUS = { act: "Active", semi: "Semi-active", care: "Sous garde" };
const STATE_NAMES = { AK: "Alaska", HI: "Hawaï", PR: "Porto Rico" };

