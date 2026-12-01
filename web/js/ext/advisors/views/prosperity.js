// Prosperity & Housing advisor: tax-filer earnings (CRA), income vs home values, poverty, rents and unemployment.
// The housing sections have no Quebec data yet (home value, rent): they show nothing for the places that lack it.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { money, dollars, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend, shareBar, stackedBars } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, lensButton, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { fixed } from "../../../format.js";
import { EARN_MIX, EARN_MIN_RETURNS } from "../../../earnings.js";

const METRO_MIN = 50000;
const BIG_METRO = 100000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const ne = n.earnings; // CRA tax statistics for the whole province (nation.json), null if absent
  const { states, metros, counties } = data.levels;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Revenu d’emploi moyen", value: dollars(ne?.average_employment), sub: ne ? `par déclarant, ${ne.year}` : "non publié" },
    { label: "Revenu médian", value: dollars(n.median_income), sub: "par ménage, 2020" },
    { label: "Valeur foncière moyenne", value: money(n.home_value), sub: fin(n.home_value) && fin(n.median_income) && n.median_income > 0 ? `résidence d’un logement · ${fixed(n.home_value / n.median_income, 1)}× le revenu` : "non publiée pour le Québec" },
    { label: "Chômage", value: pct(n.unemployment), sub: data.vintage },
  ]));

  // --- earnings (CRA tax statistics) ----------------------------------------------------------------------------
  const earnRows = metros.rows.filter((r) => fin(r.v.earn_employment) && (r.ref.earnings?.returns ?? 0) >= EARN_MIN_RETURNS)
    .sort((a, b) => b.v.earn_employment - a.v.earn_employment);
  if (earnRows.length) {
    const eBody = section(el, { title: "Revenu d’emploi par ville", kicker: `Déclarants, année d’imposition ${ne?.year ?? ""}`, note: `Revenu d’emploi moyen des déclarants qui en ont un, selon la ville où ils habitent. C’est une <b>moyenne</b> (le travail à temps partiel et pour une partie de l’année y compte) : elle n’est pas comparable au revenu médian des ménages du recensement. Les villes de moins de ${count3(EARN_MIN_RETURNS)} déclarations, dont la moyenne est trop instable, ne sont pas classées.` });
    const earnItem = (r) => {
      const v = r.v.earn_employment, us = ne?.average_employment;
      return { key: r.key, label: r.name, sub: r.sub, value: v, text: dollars(v), tone: us && v > us * 1.03 ? "good" : us && v < us * 0.97 ? "bad" : null, row: r };
    };
    const eOpts = { max: earnRows[0].v.earn_employment, onHover: (x) => link.hover(x ? rowsHighlight(metros, [x.row]) : null), onClick: (x) => metros.focus(x.row) };
    eBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus élevés</h4>`);
    barList(eBody, { ...eOpts, rows: earnRows.slice(0, 10).map(earnItem), ariaLabel: "Revenu d’emploi moyen le plus élevé" });
    eBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus bas</h4>`);
    barList(eBody, { ...eOpts, rows: earnRows.slice(-5).map(earnItem), ariaLabel: "Revenu d’emploi moyen le plus bas" });
    if (ne?.average_employment) eBody.insertAdjacentHTML("beforeend", `<p class="adv-note">Moyenne de l’ensemble du Québec : <b>${esc(dollars(ne.average_employment))}</b> (vert au-dessus, rouge au-dessous, à ±3 % près).</p>`);
  }

  // --- where the income comes from --------------------------------------------------------------------------------
  const mixCities = metros.rows.filter((r) => EARN_MIX.some((s) => fin(r.v[`mix_${s.key}`])))
    .sort((a, b) => (b.v.mix_employment ?? 0) - (a.v.mix_employment ?? 0));
  if (mixCities.length) {
    const mBody = section(el, { title: "D’où vient le revenu", kicker: `Déclarants, année d’imposition ${ne?.year ?? ""}`, note: "Part du revenu total des déclarants selon la source. Une ville de retraités tire une plus grande part de ses pensions; une ville minière ou industrielle, de l’emploi. Les parts ne totalisent pas tout à fait 100 % (arrondis, déductions)." });
    if (ne?.mix) {
      shareBar(mBody, { parts: EARN_MIX.map((s) => ({ key: s.key, label: s.label, value: ne.mix[s.key] || 0, color: s.color, text: fin(ne.mix[s.key]) ? pct(ne.mix[s.key]) : "–" })) });
    }
    mBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les villes, de la plus à la moins tournée vers l’emploi</h4>`);
    const byKey = new Map(mixCities.map((r) => [r.key, r]));
    stackedBars(mBody, {
      rows: mixCities.map((r) => ({ key: r.key, label: r.name, sub: r.sub, parts: Object.fromEntries(EARN_MIX.map((s) => [s.key, r.v[`mix_${s.key}`]])), text: fin(r.v.mix_employment) ? pct(r.v.mix_employment) : "–" })),
      keys: EARN_MIX.map((s) => ({ key: s.key, label: s.label, color: s.color })),
      normalize: true, fmt: (v) => pct(v), ariaLabel: "Part de chaque source dans le revenu total, par ville",
      onHover: (x) => link.hover(x?.row ? rowsHighlight(metros, [byKey.get(x.row.key)]) : null),
      onClick: (x) => metros.focus(byKey.get(x.row.key)),
    });
  }

  // --- income vs home value -------------------------------------------------------------------------------------
  const aBody = section(el, { title: "Le coût d’un logement", note: "Valeur foncière moyenne d’une résidence d’un logement (rôles d’évaluation) selon le revenu médian des ménages : une moyenne foncière, non un prix médian de vente. Pour les villes, la valeur est celle de leurs MRC, pondérée selon la population dans la ville. Les lignes pointillées marquent 3, 5 et 8 ans de revenu : au-dessus, les logements sont plus difficiles à payer. Tracez un rectangle pour sélectionner des endroits; survolez la carte pour en trouver un ici." });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  let level = counties ? "counties" : "metros";
  segmented(aCtl, { label: "Territoires", value: level, options: [...(counties ? [{ value: "counties", label: "MRC" }] : []), { value: "metros", label: "Villes" }], onChange: (v) => { level = v; drawAfford(); } });
  for (const [id, label] of [["income", "Lentille du revenu"], ["home", "Lentille de la valeur des logements"]]) {
    const b = lensButton(app, id, label);
    if (b) aCtl.appendChild(b);
  }
  const ratioDomain = [2, 10];
  const ratioColor = colorScale({ type: "seq", domain: ratioDomain, ramp: RAMPS.heat });
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income : r.v.median_income);
  const ratioOf = (r) => (fin(r.v.home_value) && fin(inc(r)) && inc(r) > 0 ? r.v.home_value / inc(r) : null);
  const scatter = createScatter(aBody, {
    height: 310, points: [],
    x: { label: "Revenu médian des ménages", fmt: money, log: true },
    y: { label: "Valeur foncière moyenne d’une résidence", fmt: money, log: true },
    size: { label: "Population", fmt: count3, max: 14, min: 1.4 },
    refLines: [{ k: 3, label: "3×" }, { k: 5, label: "5×" }, { k: 8, label: "8×" }],
    color: (c) => ratioColor(c), colorLabel: "Valeur ÷ revenu", colorFmt: (v) => `×${fixed(+v, 1)}`,
    onHover: (p) => { link.hover(p ? rowsHighlight(lv(), [p.row]) : null); affTable.setHot(p ? p.key : null, false); },
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      affTable.setSelected(set);
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${level === "counties" ? "MRC sélectionnées" : "villes sélectionnées"} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} personnes ${frameBtn()}<button type="button" class="adv-mini" data-clear>Effacer</button>` : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: ratioDomain, fmt: (v) => `×${v}`, label: "Valeur du logement ÷ revenu" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); affTable.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  aBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Tableau d’abordabilité</h4>`);
  const affTable = createTable(aBody, {
    caption: "Valeur du logement par rapport au revenu", rank: true, maxHeight: 260, rows: [], search: "Rechercher un endroit",
    columns: [
      { key: "name", label: "Endroit", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "inc", label: "Revenu", value: inc, text: (r) => money(inc(r)) },
      { key: "home", label: "Logement", value: (r) => r.v.home_value, text: (r) => money(r.v.home_value) },
      { key: "ratio", label: "Rapport", value: (r) => ratioOf(r), html: (r) => fin(ratioOf(r)) ? `<span class="dot" style="background:${ratioColor(ratioOf(r))}"></span>×${fixed(ratioOf(r), 1)}` : "–" },
    ],
    sort: { key: "ratio", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(lv(), [r]) : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => lv().focus(r),
  });
  function drawAfford() {
    clearSel();
    const rows = lv().rows.filter((r) => fin(ratioOf(r)));
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: inc(r), y: r.v.home_value, s: r.v.population, c: ratioOf(r), label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
    affTable.setRows(rows);
  }
  drawAfford();

  // --- poverty --------------------------------------------------------------------------------------------------
  let povHist = null;
  if (counties) {
    const pBody = section(el, { title: "Pauvreté", note: "MRC selon la part de personnes sous le seuil de faible revenu. Survolez une barre pour cerner ces MRC; le tableau les énumère toutes." });
    const pCtl = document.createElement("div");
    pCtl.className = "adv-row";
    pBody.appendChild(pCtl);
    const lb = lensButton(app, "lowincome", "Lentille du faible revenu");
    if (lb) pCtl.appendChild(lb);
    const pHost = document.createElement("div");
    pBody.appendChild(pHost);
    const usPov = (() => {
      let a = 0, w = 0;
      for (const r of counties.rows) if (fin(r.v.lowincome) && fin(r.v.population)) { a += r.v.lowincome * r.v.population; w += r.v.population; }
      return w ? a / w : null;
    })();
    povHist = histogram(pHost, {
      values: counties.rows.map((r) => ({ key: r.key, v: r.v.lowincome, w: r.v.population })), bins: 30, domain: [0, 0.45], height: 120,
      fmt: (v) => fmtShort("pct", v), unitLabel: "MRC", label: "Histogramme des taux de pauvreté des MRC",
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(t),
      markers: fin(usPov) ? [{ v: usPov, label: `Québec ${pct(usPov)}` }] : [],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
    });
    const povTable = createTable(pBody, {
      caption: "Taux de pauvreté des MRC", rank: true, maxHeight: 240, rows: counties.rows.filter((r) => fin(r.v.lowincome)), search: "Rechercher une MRC",
      columns: [
        { key: "name", label: "MRC", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
        { key: "population", label: "Population", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
        { key: "poverty", label: "Pauvreté", value: (r) => r.v.lowincome, text: (r) => pct(r.v.lowincome), bar: { max: 0.5, color: "rgba(232,119,74,.4)" } },
        { key: "income", label: "Revenu", value: (r) => r.v.income, text: (r) => money(r.v.income) },
      ],
      sort: { key: "poverty", dir: "desc" },
      onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
      onClick: (r) => counties.focus(r),
    });
    ctx.cleanup(() => povTable.destroy());
  }

  // --- rent -----------------------------------------------------------------------------------------------------
  const rBody = section(el, { title: "Fardeau du loyer par ville", note: `Loyer médian × 12 ÷ revenu médian des ménages, pour les villes de ${count3(METRO_MIN)} habitants et plus. Rapport de deux médianes : les locataires gagnent généralement moins que le ménage médian, leur fardeau réel est donc plus élevé.` });
  const rentRows = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: `${dollars(x.r.v.median_rent)}/mois`, value: x.v, text: pct(x.v), row: x.r }));
  const rOpts = { onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row) };
  const hi = topBy(metros.rows, (r) => r.v.rent_burden, { n: 10, min: METRO_MIN });
  const lo = topBy(metros.rows, (r) => r.v.rent_burden, { n: 5, min: METRO_MIN, asc: true });
  const rmax = Math.max(...hi.map((x) => x.v));
  rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus lourds</h4>`);
  barList(rBody, { ...rOpts, rows: rentRows(hi), max: rmax, ariaLabel: "Fardeau du loyer le plus lourd" });
  rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus légers</h4>`);
  barList(rBody, { ...rOpts, rows: rentRows(lo), max: rmax, ariaLabel: "Fardeau du loyer le plus léger" });

  // --- unemployment ---------------------------------------------------------------------------------------------
  const uBody = section(el, { title: "Chômage", note: `Personnes en chômage ÷ population active (${esc(data.vintage)}). Villes de ${count3(BIG_METRO)} habitants et plus.` });
  const uHost = document.createElement("div");
  let uLevel = "states";
  segmented(uBody, { label: "Territoires", value: uLevel, options: [{ value: "states", label: "Régions" }, { value: "metros", label: "Grandes villes" }], onChange: (v) => { uLevel = v; drawU(); } });
  uBody.appendChild(uHost);
  function drawU() {
    uHost.innerHTML = "";
    const lvU = uLevel === "states" ? states : metros;
    const min = uLevel === "states" ? 0 : BIG_METRO;
    const high = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min });
    const low = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min, asc: true });
    const max = Math.max(...high.map((x) => x.v));
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: uLevel === "metros" ? x.r.sub : "", value: x.v, text: pct(x.v), tone: x.v > n.unemployment * 1.03 ? "bad" : x.v < n.unemployment * 0.97 ? "good" : null, row: x.r }));
    const o = { max, onHover: (r) => link.hover(r ? rowsHighlight(lvU, [r.row]) : null), onClick: (r) => lvU.focus(r.row) };
    uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus élevés</h4>`);
    barList(uHost, { ...o, rows: mk(high) });
    uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Les plus bas</h4>`);
    barList(uHost, { ...o, rows: mk(low) });
  }
  drawU();

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["cra_sipr", "statcan_industry", "statcan_census_cd", "statcan_citizens", "mamh_profil_financier"], [
    `Revenus d’emploi et composition du revenu\u00a0: ${esc(ne ? (data.nation.earnings_vintage || "Agence du revenu du Canada") : "Agence du revenu du Canada")}, selon le lieu de résidence des déclarants, pour les villes seulement (l’ARC ne publie rien pour les MRC ni les régions). Ce sont des moyennes de déclarants, non des médianes de ménages.`,
    `Les chiffres des villes et des régions datent de ${esc(data.vintage)}; ceux des MRC, de ${esc(data.countyVintage)}, et peuvent être en retard dans les marchés en forte hausse.`,
    "Les valeurs des logements sont les estimations des propriétaires de leur prix de vente, non des prix de vente réels.",
    "Le rapport loyer ÷ revenu compare deux médianes de ménages différents : c’est un repère approximatif, non la part des locataires qui ont un fardeau excessif.",
    "La pauvreté utilise des seuils officiels identiques partout, qui ne tiennent pas compte du coût de la vie local.",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} des plus petites MRC sont plus petites qu’un hexagone : les sélectionner ne cerclera rien sur la carte.`] : []),
  ]));

  return {
    onMapHover(h) {
      const l = lv();
      const r = h.cell >= 0 ? l.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      affTable.setHot(r ? r.key : null);
      if (povHist && counties) {
        const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
        povHist.setHot(c ? povHist.binOf(c.v.lowincome)?.i ?? null : null);
      }
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
