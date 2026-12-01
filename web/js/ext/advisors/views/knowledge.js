// Knowledge advisor: degrees, cellular coverage and the Science yield.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens } from "../core/lenses.js";
import { fixed } from "../../../format.js";

const METRO_MIN = 50000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nation = app.data.nation;
  const { metros, counties } = data.levels;
  const sci = nation.yields?.find((y) => y.key === "science");
  const usSci = n.yields?.science;
  const usShare = ratio(usSci, n.employed);
  const wavg = (k) => {
    if (!counties) return null;
    let a = 0, w = 0;
    for (const r of counties.rows) if (fin(r.v[k]) && fin(r.v.population)) { a += r.v[k] * r.v.population; w += r.v.population; }
    return w ? a / w : null;
  };

  // Cellular coverage of the province: the mean of the hex values (hexes are equal in area) of the lens, if it was built.
  const coverage = (() => {
    const v = (app.lensById?.get("cellular")?.values || []).filter((x) => x != null);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  })();
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Emplois en science", value: count3(usSci), sub: `${pct(usShare)} des personnes en emploi`, color: sci?.color },
    { label: "Titulaires d’un diplôme", value: pct(wavg("bachelors")), sub: "adultes 25+, baccalauréat ou plus" },
    ...(coverage != null ? [{ label: "Couverture cellulaire", value: pct(coverage), sub: "du territoire municipalisé" }] : []),
  ]));

  // --- the map: degrees by default (the scatter's x axis), or the Science yield's share by metro ----------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: counties ? "bachelors" : "science",
    options: [
      ...(counties ? [{ value: "bachelors", label: "Diplômes", lens: () => "bachelors" }] : []),
      { value: "science", label: "Emplois en science", lens: () => scienceLens(data) },
      ...(counties && app.lensById?.get("cellular") ? [{ value: "cellular", label: "Couverture cellulaire", lens: () => "cellular" }] : []),
      { value: "terrain", label: "Relief", lens: () => null },
    ],
  });

  // --- science yield --------------------------------------------------------------------------------------------
  const sBody = section(el, { title: "Le rendement Science", note: `${esc(sci?.description || "Personnes en emploi dans les services professionnels, scientifiques et techniques et dans l’information.")} Villes de ${count3(METRO_MIN)} habitants et plus pour le classement par part.` });
  const sHost = document.createElement("div");
  let mode = "share";
  segmented(sBody, { label: "Classer par", value: mode, options: [{ value: "share", label: "Part des emplois" }, { value: "abs", label: "Plus d’emplois" }], onChange: (v) => { mode = v; drawSci(); } });
  const sMap = document.createElement("button");
  sMap.type = "button";
  sMap.className = "adv-mini";
  sMap.textContent = "Colorer la carte selon les emplois en science";
  sMap.addEventListener("click", () => picker.set("science"));
  sBody.querySelector(".adv-seg")?.after(sMap);
  sBody.appendChild(sHost);
  const share = (r) => ratio(r.v.y_science, r.v.employed);
  function drawSci() {
    sHost.innerHTML = "";
    const list = mode === "abs" ? topBy(metros.rows, (r) => r.v.y_science, { n: 12 }) : topBy(metros.rows, share, { n: 12, min: METRO_MIN });
    barList(sHost, {
      rank: true, ariaLabel: "Chefs de file en science",
      rows: list.map((x) => ({ key: x.r.key, label: x.r.name, sub: mode === "abs" ? pct(share(x.r)) : `×${fixed(share(x.r) / usShare, 2)} Québec`, value: x.v, text: mode === "abs" ? count3(x.v) : pct(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null),
      onClick: (r) => metros.focus(r.row),
    });
  }
  drawSci();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">counties.json n’est pas généré : les graphiques par MRC sont absents.</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["statcan_industry"], []));
    return {};
  }

  // --- degrees vs income ----------------------------------------------------------------------------------------
  const dBody = section(el, { title: "Diplômes et revenu", note: "Part des adultes titulaires d’un baccalauréat ou plus selon le revenu médian des ménages; couleur = couverture cellulaire (MRC seulement). Tracez pour sélectionner; survolez la carte pour trouver un endroit." });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "counties";
  segmented(dCtl, { label: "Territoires", value: level, options: [{ value: "counties", label: "MRC" }, { value: "metros", label: "Villes" }], onChange: (v) => { level = v; drawDeg(); } });
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income : r.v.median_income);
  const bbDom = [0, 1];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: "Adultes diplômés", fmt: (v) => fmtShort("pct", v) },
    y: { label: "Revenu médian des ménages", fmt: money, log: true },
    size: { label: "Population", fmt: count3, max: 14, min: 1.4 },
    color: (c) => bbColor(c), colorLabel: "Couverture cellulaire", colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${level === "counties" ? "MRC" : "villes"} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} personnes ${frameBtn()}<button type="button" class="adv-mini" data-clear>Effacer</button>` : "";
    },
  });
  dBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: "Territoire municipalisé couvert" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  dBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  function drawDeg() {
    clearSel();
    const rows = lv().rows;
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v.bachelors, y: inc(r), s: r.v.population, c: r.v.cellular, label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
  }
  drawDeg();

  // --- cellular coverage ------------------------------------------------------------------------------------------------
  const bBody = section(el, { title: "Qui est hors réseau", note: "MRC selon la part de leur territoire municipalisé où un appareil cellulaire peut être utilisé (superficie, non population; les territoires non organisés n’y figurent pas). Survolez une barre pour cerner ces MRC." });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  const bbHist = histogram(bHost, {
    values: counties.rows.map((r) => ({ key: r.key, v: r.v.cellular })), bins: 30, domain: [0, 1], height: 120,
    fmt: (v) => fmtShort("pct", v), unitLabel: "MRC", label: "Histogramme de la couverture cellulaire des MRC",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
  });
  createTable(bBody, {
    caption: "Couverture cellulaire par MRC", rank: true, maxHeight: 240, search: "Rechercher une MRC",
    rows: counties.rows.filter((r) => fin(r.v.cellular)),
    columns: [
      { key: "name", label: "MRC", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "Population", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "cellular", label: "Couverture", value: (r) => r.v.cellular, text: (r) => pct(r.v.cellular), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
      { key: "bachelors", label: "Diplômes", value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors) },
    ],
    sort: { key: "cellular", dir: "asc" },
    onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
    onClick: (r) => counties.focus(r),
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["statcan_industry", "statcan_census_cd", "msp_couverture_cellulaire"], [
    "Les emplois en science sont comptés là où les personnes habitent, non là où elles travaillent, et couvrent des industries entières (la réceptionniste d’un cabinet juridique compte; le chercheur d’un hôpital, non).",
    `Les diplômes sont des chiffres de MRC de ${esc(data.countyVintage)}; les valeurs des villes sont des cumuls de leurs MRC pondérés selon la population. La couverture cellulaire est celle des municipalités (couches de la desserte 9-1-1, tous réseaux confondus) et n’existe que par MRC.`,
    "La carte des emplois en science ne colore que les villes (RMR et AR); les hexagones gris sont hors de celles-ci, car les rendements omettent les petits territoires.",
    "La couverture cellulaire est mesurée en superficie : une MRC peu peuplée mais très étendue peut sembler mal desservie alors que presque tous ses habitants sont couverts.",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} des plus petites MRC sont plus petites qu’un hexagone : les sélectionner ne cerclera rien sur la carte.`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? lv().rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      bbHist.setHot(c ? bbHist.binOf(c.v.cellular)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
