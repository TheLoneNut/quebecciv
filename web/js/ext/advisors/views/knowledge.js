// Knowledge advisor: degrees, broadband and the Science yield.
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

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Emplois en science", value: count3(usSci), sub: `${pct(usShare)} des personnes en emploi`, color: sci?.color },
    { label: "Titulaires d’un diplôme", value: pct(wavg("bachelors")), sub: "adultes 25+, baccalauréat ou plus" },
    { label: "Internet haut débit", value: pct(wavg("broadband")), sub: "des foyers abonnés" },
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
      ...(counties ? [{ value: "broadband", label: "Haut débit", lens: () => "broadband" }] : []),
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
  const dBody = section(el, { title: "Diplômes et revenu", note: "Part des adultes titulaires d’un baccalauréat ou plus selon le revenu médian des ménages; couleur = haut débit. Tracez pour sélectionner; survolez la carte pour trouver un endroit." });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "counties";
  segmented(dCtl, { label: "Territoires", value: level, options: [{ value: "counties", label: "MRC" }, { value: "metros", label: "Villes" }], onChange: (v) => { level = v; drawDeg(); } });
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income : r.v.median_income);
  const bbDom = robustDomain(counties.rows.map((r) => r.v.broadband), 0.02) || [0.7, 0.95];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: "Adultes diplômés", fmt: (v) => fmtShort("pct", v) },
    y: { label: "Revenu médian des ménages", fmt: money, log: true },
    size: { label: "Population", fmt: count3, max: 14, min: 1.4 },
    color: (c) => bbColor(c), colorLabel: "Haut débit", colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${level === "counties" ? "MRC" : "villes"} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} personnes ${frameBtn()}<button type="button" class="adv-mini" data-clear>Effacer</button>` : "";
    },
  });
  dBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: "Ménages avec haut débit" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  dBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  function drawDeg() {
    clearSel();
    const rows = lv().rows;
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v.bachelors, y: inc(r), s: r.v.population, c: r.v.broadband, label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
  }
  drawDeg();

  // --- broadband ------------------------------------------------------------------------------------------------
  const bBody = section(el, { title: "Qui est hors ligne", note: "MRC selon la part des ménages ayant un abonnement Internet haut débit (câble, fibre, DSL, satellite ou forfait de données cellulaires). Survolez une barre pour cerner ces MRC." });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  const bbHist = histogram(bHost, {
    values: counties.rows.map((r) => ({ key: r.key, v: r.v.broadband })), bins: 30, domain: [0.5, 1], height: 120,
    fmt: (v) => fmtShort("pct", v), unitLabel: "MRC", label: "Histogramme de la part de haut débit des MRC",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
  });
  createTable(bBody, {
    caption: "Haut débit par MRC", rank: true, maxHeight: 240, search: "Rechercher une MRC",
    rows: counties.rows.filter((r) => fin(r.v.broadband)),
    columns: [
      { key: "name", label: "MRC", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "Population", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "broadband", label: "Haut débit", value: (r) => r.v.broadband, text: (r) => pct(r.v.broadband), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
      { key: "bachelors", label: "Diplômes", value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors) },
    ],
    sort: { key: "broadband", dir: "asc" },
    onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
    onClick: (r) => counties.focus(r),
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["statcan_industry", "statcan_census_cd"], [
    "Les emplois en science sont comptés là où les personnes habitent, non là où elles travaillent, et couvrent des industries entières (la réceptionniste d’un cabinet juridique compte; le chercheur d’un hôpital, non).",
    `Les diplômes et le haut débit sont des chiffres de MRC de ${esc(data.countyVintage)}; les valeurs des villes sont des cumuls de leurs MRC pondérés selon la population.`,
    "La carte des emplois en science ne colore que les villes (RMR et AR); les hexagones gris sont hors de celles-ci, car les rendements omettent les petits territoires.",
    "Le haut débit désigne tout abonnement payant, y compris un forfait de données mobile : il mesure l’accès à domicile, non la vitesse.",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} des plus petites MRC sont plus petites qu’un hexagone : les sélectionner ne cerclera rien sur la carte.`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? lv().rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      bbHist.setHot(c ? bbHist.binOf(c.v.broadband)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
